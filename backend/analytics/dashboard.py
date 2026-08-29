"""Fixed Query Tool specs behind /api/dashboard.

The dashboard is a set of saved questions, not a second analytics engine. Every
tile here is a `QuerySpec` executed by the same `run_query` the AI layer uses,
so a KPI card and a chat answer to the same question cannot disagree.
"""

from __future__ import annotations

from typing import Any

import psycopg
from pydantic import BaseModel

from backend.analytics.dimensions import Dimension, Granularity
from backend.analytics.metrics import Metric
from backend.analytics.query_tool import run_query
from backend.analytics.spec import Filters, QuerySpec, QueryResult, ResolvedWindow


#: (key, title, QuerySpec fields). Filters are supplied per request.
Tile = tuple[str, str, dict[str, Any]]

KPI_TILES: tuple[Tile, ...] = (
    ("total_orders", "Total orders", {"metric": Metric.TOTAL_ORDERS}),
    ("delivered_orders", "Delivered", {"metric": Metric.DELIVERED_ORDERS}),
    ("delayed_orders", "Delayed", {"metric": Metric.DELAYED_ORDERS}),
    ("on_time_rate", "On-time rate", {"metric": Metric.ON_TIME_RATE}),
    ("avg_delivery_days", "Avg delivery time", {"metric": Metric.AVG_DELIVERY_DAYS}),
)

CHART_TILES: tuple[Tile, ...] = (
    ("order_volume_over_time", "Order volume over time",
     {"metric": Metric.ORDER_VOLUME, "granularity": Granularity.MONTH}),
    ("status_breakdown", "Delivery performance",
     {"metric": Metric.ORDER_VOLUME, "dimension": Dimension.STATUS}),
    ("delay_rate_by_carrier", "Delay rate by carrier",
     {"metric": Metric.DELAY_RATE, "dimension": Dimension.CARRIER}),
    ("orders_by_region", "Orders by region",
     {"metric": Metric.ORDER_VOLUME, "dimension": Dimension.REGION}),
    ("orders_by_warehouse", "Orders by warehouse",
     {"metric": Metric.ORDER_VOLUME, "dimension": Dimension.WAREHOUSE}),
)


class DashboardItem(BaseModel):
    key: str
    title: str
    result: QueryResult


class DashboardResponse(BaseModel):
    window: ResolvedWindow
    kpis: list[DashboardItem]
    charts: list[DashboardItem]


def _items(tiles: tuple[Tile, ...], filters: Filters, connection) -> list[DashboardItem]:
    return [
        DashboardItem(
            key=key,
            title=title,
            result=run_query(QuerySpec(filters=filters, **fields), connection),
        )
        for key, title, fields in tiles
    ]


def build_dashboard(filters: Filters, connection: psycopg.Connection) -> DashboardResponse:
    kpis = _items(KPI_TILES, filters, connection)
    charts = _items(CHART_TILES, filters, connection)
    return DashboardResponse(
        window=kpis[0].result.explainability.resolved_window,
        kpis=kpis,
        charts=charts,
    )
