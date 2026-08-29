"""Monthly demand history, zero-filled.

A month with no orders is real information — demand was zero — so gaps are
filled rather than skipped. Skipping them would shorten the series and make a
trailing average silently average the wrong months.

Target names are matched case-insensitively and the canonical spelling is
returned, because callers include a language model repeating whatever the user
typed ("predict demand for crayons").
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import psycopg

SPAN_SQL = """
SELECT date_trunc('month', min(order_date))::date,
       date_trunc('month', max(order_date))::date
FROM logistics_orders
"""

MONTHLY_SQL = """
SELECT date_trunc('month', order_date)::date AS month,
       sum(quantity)::float                  AS quantity,
       max({name_column})                    AS canonical
FROM logistics_orders
WHERE upper({match_column}) = upper(%s)
GROUP BY month
ORDER BY month
"""

#: One lookup answers three questions about a SKU: does it exist, how many
#: months does it appear in, and which category is its parent.
SKU_PROFILE_SQL = """
SELECT count(DISTINCT date_trunc('month', order_date))::int AS observed_months,
       max(sku)                                             AS canonical,
       max(product_category)                                AS category
FROM logistics_orders
WHERE upper(sku) = upper(%s)
"""


@dataclass(frozen=True)
class MonthPoint:
    month: date
    quantity: float


@dataclass(frozen=True)
class SkuProfile:
    canonical: str
    category: str
    observed_months: int


def add_months(value: date, months: int) -> date:
    total = value.year * 12 + (value.month - 1) + months
    return date(total // 12, total % 12 + 1, 1)


def dataset_month_span(connection: psycopg.Connection) -> tuple[date, date]:
    with connection.cursor() as cursor:
        cursor.execute(SPAN_SQL)
        return cursor.fetchone()


def monthly_quantity(
    connection: psycopg.Connection,
    span: tuple[date, date],
    *,
    category: str | None = None,
    sku: str | None = None,
) -> tuple[str, list[MonthPoint]] | None:
    """Zero-filled monthly series, or None when the target does not exist.

    An empty result *is* the not-found signal: every category and SKU in this
    dataset is defined by the orders that reference it.
    """
    column = "product_category" if category else "sku"
    value = category if category else sku

    with connection.cursor() as cursor:
        cursor.execute(
            MONTHLY_SQL.format(name_column=column, match_column=column), [value]
        )
        rows = cursor.fetchall()

    if not rows:
        return None

    observed = {month: quantity for month, quantity, _ in rows}
    canonical = rows[0][2]

    first, last = span
    points: list[MonthPoint] = []
    month = first
    while month <= last:
        points.append(MonthPoint(month=month, quantity=observed.get(month, 0.0)))
        month = add_months(month, 1)
    return canonical, points


def sku_profile(connection: psycopg.Connection, sku: str) -> SkuProfile | None:
    with connection.cursor() as cursor:
        cursor.execute(SKU_PROFILE_SQL, [sku])
        observed_months, canonical, category = cursor.fetchone()
    if not canonical:
        return None
    return SkuProfile(canonical=canonical, category=category, observed_months=observed_months)
