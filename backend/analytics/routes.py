"""HTTP surface for analytics.

Handlers stay thin on purpose: they parse query parameters into a `Filters`
model and hand off. No metric formula, threshold or SQL appears in this file.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Iterator

import psycopg
from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from backend.analytics import dashboard as dashboard_module
from backend.analytics.dimensions import LABELS, Dimension, Granularity
from backend.analytics.metrics import DEFINITIONS, Metric
from backend.analytics.query_tool import dataset_bounds
from backend.analytics.spec import MIN_SAMPLE_SIZE, Filters
from backend.analytics.timewindow import RelativeWindow
from backend.db import runtime_connection

router = APIRouter(prefix="/api", tags=["analytics"])

FILTER_VALUES_SQL = """
SELECT 'carrier' AS field, carrier AS value FROM logistics_orders GROUP BY 1, 2
UNION ALL SELECT 'region', region FROM logistics_orders GROUP BY 1, 2
UNION ALL SELECT 'warehouse', warehouse FROM logistics_orders GROUP BY 1, 2
UNION ALL SELECT 'product_category', product_category FROM logistics_orders GROUP BY 1, 2
UNION ALL SELECT 'status', status FROM logistics_orders GROUP BY 1, 2
ORDER BY 1, 2
"""


def get_connection() -> Iterator[psycopg.Connection]:
    with runtime_connection() as connection:
        yield connection


Connection = Annotated[psycopg.Connection, Depends(get_connection)]


class MetricInfo(BaseModel):
    key: Metric
    label: str
    unit: str
    definition: str
    denominator: str | None


class DatasetInfo(BaseModel):
    first_order_date: date
    last_order_date: date
    anchor: date
    note: str


class MetaResponse(BaseModel):
    dataset: DatasetInfo
    metrics: list[MetricInfo]
    dimensions: dict[str, str]
    granularities: list[str]
    relative_windows: list[str]
    filter_values: dict[str, list[str]]
    min_sample_size: int


@router.get("/meta", response_model=MetaResponse)
def meta(connection: Connection) -> MetaResponse:
    """Everything the UI needs to render filters and explain metrics.

    The anchor lives here so the frontend never hardcodes it: relative phrases
    resolve against the dataset's last order date, not today's.
    """
    bounds = dataset_bounds(connection)

    values: dict[str, list[str]] = {}
    with connection.cursor() as cursor:
        cursor.execute(FILTER_VALUES_SQL)
        for field, value in cursor.fetchall():
            values.setdefault(field, []).append(value)

    return MetaResponse(
        dataset=DatasetInfo(
            first_order_date=bounds.first_order_date,
            last_order_date=bounds.last_order_date,
            anchor=bounds.anchor,
            note=(
                "Relative dates resolve against the dataset anchor, not the "
                "current date. The data ends before today."
            ),
        ),
        metrics=[
            MetricInfo(
                key=d.key,
                label=d.label,
                unit=d.unit.value,
                definition=d.definition,
                denominator=d.sample_expression,
            )
            for d in DEFINITIONS.values()
        ],
        dimensions={d.value: LABELS[d] for d in Dimension},
        granularities=[g.value for g in Granularity],
        relative_windows=[w.value for w in RelativeWindow],
        filter_values=values,
        min_sample_size=MIN_SAMPLE_SIZE,
    )


@router.get("/dashboard", response_model=dashboard_module.DashboardResponse)
def dashboard(
    connection: Connection,
    window: RelativeWindow = RelativeWindow.ALL_TIME,
    date_from: date | None = None,
    date_to: date | None = None,
    region: Annotated[list[str], Query()] = [],
    carrier: Annotated[list[str], Query()] = [],
) -> dashboard_module.DashboardResponse:
    """Dashboard KPIs and charts.

    `status` is deliberately not a filter here: it is the measure the delivery
    KPIs are built from, so filtering by it would zero out the delayed count and
    flatten the delay-rate chart.
    """
    filters = Filters(
        window=window, date_from=date_from, date_to=date_to, region=region, carrier=carrier
    )
    return dashboard_module.build_dashboard(filters, connection)
