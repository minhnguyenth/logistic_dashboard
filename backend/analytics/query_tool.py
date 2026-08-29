"""Execute a QuerySpec and describe what it did.

This is the only place that runs an analytical query. `/api/dashboard` calls it
with fixed specs and the AI layer calls it with model-produced specs, so the two
surfaces cannot drift apart: there is one implementation of every metric.
"""

from __future__ import annotations

from typing import Any

import psycopg

from backend.analytics.compiler import compile_query
from backend.analytics.dimensions import LABELS, Dimension
from backend.analytics.metrics import Unit, definition_for
from backend.analytics.spec import (
    MIN_SAMPLE_SIZE,
    ChartConfig,
    Explainability,
    QueryResult,
    QuerySpec,
    ResolvedWindow,
    ResultRow,
)
from backend.analytics.timewindow import DatasetBounds, DateRange, resolve_window

BOUNDS_SQL = "SELECT min(order_date), max(order_date) FROM logistics_orders"

FILTER_VALUES_SQL = """
SELECT 'carrier' AS field, carrier AS value FROM logistics_orders GROUP BY 1, 2
UNION ALL SELECT 'region', region FROM logistics_orders GROUP BY 1, 2
UNION ALL SELECT 'warehouse', warehouse FROM logistics_orders GROUP BY 1, 2
UNION ALL SELECT 'product_category', product_category FROM logistics_orders GROUP BY 1, 2
UNION ALL SELECT 'status', status FROM logistics_orders GROUP BY 1, 2
ORDER BY 1, 2
"""


def distinct_filter_values(connection: psycopg.Connection) -> dict[str, list[str]]:
    """Every value a filter can legally take. Shared by /api/meta and the
    orchestrator's value resolver, so the model is offered exactly what the UI
    offers."""
    values: dict[str, list[str]] = {}
    with connection.cursor() as cursor:
        cursor.execute(FILTER_VALUES_SQL)
        for field, value in cursor.fetchall():
            values.setdefault(field, []).append(value)
    return values


def dataset_bounds(connection: psycopg.Connection) -> DatasetBounds:
    """First and last order date. One aggregate over 400 rows; not worth caching."""
    with connection.cursor() as cursor:
        cursor.execute(BOUNDS_SQL)
        first, last = cursor.fetchone()
    return DatasetBounds(first_order_date=first, last_order_date=last)


def resolve_filter_window(spec: QuerySpec, bounds: DatasetBounds) -> DateRange:
    """Explicit dates win over the relative window, which is what a question
    naming its own range should do to an inherited dashboard filter."""
    filters = spec.filters
    if filters.has_explicit_dates:
        start = filters.date_from or bounds.first_order_date
        end = filters.date_to or bounds.last_order_date
        return DateRange(start=start, end=end, anchor=bounds.anchor,
                         label=f"{start.isoformat()} to {end.isoformat()}")
    return resolve_window(filters.window, bounds)


def choose_chart(spec: QuerySpec) -> ChartConfig:
    """Pick a chart from the shape of the question, not from the caller."""
    metric = definition_for(spec.metric)
    if not spec.is_grouped:
        return ChartConfig(chart_type="value", y=metric.key.value)
    if spec.granularity is not None:
        return ChartConfig(
            chart_type="line",
            x="bucket",
            y=metric.key.value,
            # Both grouped: one line per dimension value over time.
            series="label" if spec.dimension is not None else None,
        )
    # A status breakdown is parts of a whole; everything else compares groups.
    if spec.dimension is Dimension.STATUS and metric.unit is Unit.COUNT:
        return ChartConfig(chart_type="pie", x="label", y=metric.key.value)
    return ChartConfig(chart_type="bar", x="label", y=metric.key.value)


def _to_row(record: dict[str, Any], spec: QuerySpec) -> ResultRow:
    sample = record.get("sample_size")
    value = record.get("value")
    label = record.get("label")
    if label is None:
        label = LABELS[spec.dimension] if spec.dimension else "All orders"
    bucket = record.get("bucket")
    if bucket is not None and record.get("label") is None:
        label = bucket.isoformat()

    return ResultRow(
        label=str(label),
        bucket=bucket,
        value=float(value) if value is not None else None,
        sample_size=int(sample) if sample is not None else None,
        low_confidence=sample is not None and int(sample) < MIN_SAMPLE_SIZE,
    )


def _headline(rows: list[ResultRow], spec: QuerySpec) -> ResultRow | None:
    """Best qualifying group for a ranking question.

    Ranking a rate across groups of wildly different size is how a carrier with
    seven completed orders ends up as the answer, so low-confidence groups are
    reported but never lead. Chosen by value rather than display order: sorting
    alphabetically must not turn the first label into the answer. A time series
    and an alphabetical listing are not rankings, so neither has a headline.
    """
    if spec.dimension is None or spec.granularity is not None or spec.sort == "label_asc":
        return None
    qualified = [r for r in rows if not r.low_confidence and r.value is not None]
    if not qualified:
        return None
    best = min if spec.sort == "value_asc" else max
    return best(qualified, key=lambda row: row.value)


def run_query(spec: QuerySpec, connection: psycopg.Connection) -> QueryResult:
    bounds = dataset_bounds(connection)
    window = resolve_filter_window(spec, bounds)
    compiled = compile_query(spec, window)
    metric = definition_for(spec.metric)

    with connection.cursor() as cursor:
        cursor.execute(compiled.sql, compiled.params)
        columns = [c.name for c in cursor.description]
        records = [dict(zip(columns, values)) for values in cursor.fetchall()]

    rows = [_to_row(record, spec) for record in records]
    if not rows and not spec.is_grouped:
        rows = [_to_row({}, spec)]

    filters_applied = {
        field: list(values)
        for field in ("carrier", "region", "status", "product_category", "warehouse")
        if (values := getattr(spec.filters, field))
    }

    return QueryResult(
        spec=spec,
        rows=rows,
        chart=choose_chart(spec),
        headline=_headline(rows, spec),
        explainability=Explainability(
            metric=spec.metric,
            metric_label=metric.label,
            metric_definition=metric.definition,
            unit=metric.unit,
            dimension=spec.dimension,
            granularity=spec.granularity,
            denominator=metric.sample_expression,
            sample_threshold=MIN_SAMPLE_SIZE if metric.is_sample_sensitive else None,
            resolved_window=ResolvedWindow(
                start=window.start, end=window.end, anchor=window.anchor, label=window.label
            ),
            filters_applied=filters_applied,
            query_plan=compiled.query_plan,
            row_limit=spec.limit,
            total_rows=len(rows),
            truncated=len(rows) == spec.limit and spec.granularity is None,
        ),
    )
