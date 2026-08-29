"""Compile a validated QuerySpec into parameterised SQL.

Two rules hold without exception:

1. Identifiers (columns, aggregates, time grains) come only from the enums and
   tables in `metrics.py` / `dimensions.py`. They are never taken from input.
2. Values (dates, filter lists, limits) are always bound parameters.

Together those mean a caller — including the language model in ticket 6 —
chooses *from* a fixed vocabulary and can never extend it.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from backend.analytics.dimensions import COLUMNS, TRUNCATIONS, Dimension
from backend.analytics.metrics import definition_for
from backend.analytics.spec import QuerySpec
from backend.analytics.timewindow import DateRange

VIEW = "logistics_orders_enriched"

#: Filter field on the spec -> column it constrains. Also a whitelist.
FILTER_COLUMNS: dict[str, str] = {
    "carrier": "carrier",
    "region": "region",
    "status": "status",
    "product_category": "product_category",
    "warehouse": "warehouse",
}


@dataclass(frozen=True)
class CompiledQuery:
    sql: str
    params: list[Any]
    query_plan: list[str]


def compile_query(spec: QuerySpec, window: DateRange) -> CompiledQuery:
    metric = definition_for(spec.metric)
    selects: list[str] = []
    group_by: list[str] = []
    params: list[Any] = []
    plan: list[str] = [
        f"read {VIEW} (derived fields defined in db/schema.sql)",
        f"filter order_date between {window.start} and {window.end} "
        f"(resolved against dataset anchor {window.anchor})",
    ]

    if spec.granularity is not None:
        grain = TRUNCATIONS[spec.granularity]
        selects.append(f"date_trunc('{grain}', order_date)::date AS bucket")
        group_by.append("bucket")
        plan.append(f"bucket order_date by {grain}")

    if spec.dimension is not None:
        selects.append(f"{COLUMNS[spec.dimension]} AS label")
        group_by.append("label")
        plan.append(f"group by {COLUMNS[spec.dimension]}")

    selects.append(f"{metric.expression} AS value")
    plan.append(f"compute {metric.key.value}: {metric.definition}")

    if metric.is_sample_sensitive:
        selects.append(f"{metric.sample_expression} AS sample_size")
        plan.append("carry the completed-order count behind each value")

    where = ["order_date BETWEEN %s AND %s"]
    params.extend([window.start, window.end])
    for field, column in FILTER_COLUMNS.items():
        values = getattr(spec.filters, field)
        if values:
            where.append(f"{column} = ANY(%s)")
            params.append(list(values))
            plan.append(f"restrict {column} to {len(values)} value(s)")

    sql = f"SELECT {', '.join(selects)}\nFROM {VIEW}\nWHERE {' AND '.join(where)}"

    if group_by:
        sql += f"\nGROUP BY {', '.join(group_by)}"
        sql += f"\nORDER BY {_order_by(spec)}"
        # A time series is never limited. Buckets are bounded by the date range
        # and, ordered chronologically, a LIMIT would silently drop the most
        # recent data and leave a chart that looks complete.
        if spec.granularity is None:
            sql += "\nLIMIT %s"
            params.append(spec.limit)
            plan.append(f"order by {_order_by(spec)}, keep the first {spec.limit}")
        else:
            plan.append(f"order by {_order_by(spec)} (every bucket, no limit)")

    return CompiledQuery(sql=sql, params=params, query_plan=plan)


def _order_by(spec: QuerySpec) -> str:
    # A time series is only readable in date order, whatever sort was asked for.
    if spec.granularity is not None:
        return "bucket ASC"
    if spec.sort == "label_asc":
        return "label ASC"
    direction = "ASC" if spec.sort == "value_asc" else "DESC"
    return f"value {direction} NULLS LAST"


def dimension_label(dimension: Dimension | None) -> str:
    return COLUMNS[dimension] if dimension else "all orders"
