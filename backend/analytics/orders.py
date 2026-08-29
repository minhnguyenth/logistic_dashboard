"""Raw order rows for the Data tab.

Read-only browsing of the underlying data, which is what makes every aggregate
elsewhere checkable. Filters here are local to this surface: `status` is a
legitimate filter over raw rows, while filtering the *dashboard* by it would
zero out the delayed KPI and flatten the delay-rate chart.
"""

from __future__ import annotations

from typing import Any

import psycopg
from pydantic import BaseModel

MAX_PAGE_SIZE = 100
DEFAULT_PAGE_SIZE = 25

#: Filter name -> column. A whitelist, like the compiler's.
FILTER_COLUMNS = {
    "status": "status",
    "product_category": "product_category",
    "warehouse": "warehouse",
}


class Pagination(BaseModel):
    page: int
    page_size: int
    total_rows: int
    total_pages: int


class OrdersPage(BaseModel):
    rows: list[dict[str, Any]]
    pagination: Pagination


def fetch_orders(
    connection: psycopg.Connection,
    *,
    page: int = 1,
    page_size: int = DEFAULT_PAGE_SIZE,
    filters: dict[str, str | None] | None = None,
) -> OrdersPage:
    where: list[str] = []
    params: list[Any] = []
    for name, column in FILTER_COLUMNS.items():
        value = (filters or {}).get(name)
        if value:
            where.append(f"{column} = %s")
            params.append(value)

    clause = f"WHERE {' AND '.join(where)}" if where else ""

    with connection.cursor() as cursor:
        cursor.execute(f"SELECT count(*) FROM logistics_orders_enriched {clause}", params)
        total_rows = cursor.fetchone()[0]

        cursor.execute(
            f"""
            SELECT * FROM logistics_orders_enriched
            {clause}
            ORDER BY order_date DESC, order_id
            LIMIT %s OFFSET %s
            """,
            [*params, page_size, (page - 1) * page_size],
        )
        columns = [c.name for c in cursor.description]
        rows = [dict(zip(columns, values)) for values in cursor.fetchall()]

    total_pages = -(-total_rows // page_size)  # ceiling division; 0 rows -> 0 pages
    return OrdersPage(
        rows=rows,
        pagination=Pagination(
            page=page, page_size=page_size, total_rows=total_rows, total_pages=total_pages
        ),
    )
