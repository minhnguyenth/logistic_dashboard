"""Metric definitions. Every number the product reports is defined here once.

The dashboard endpoints and the AI query tool both compile these expressions;
neither computes a formula of its own, so the two paths cannot disagree.

All expressions read `logistics_orders_enriched` (db/schema.sql), which owns the
derived fields `is_late`, `is_performance_completed` and `delivery_days`.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

#: The population for delivery-performance metrics: delivered + delayed.
#: `exception` is a delivery anomaly rather than a schedule miss, and
#: `in_transit` / `canceled` have no delivery date at all. All five statuses stay
#: visible in the dashboard's reconciliation row so the 400 total still adds up.
COMPLETED = "count(*) FILTER (WHERE is_performance_completed)"

#: The population for delivery *time*: every order that actually arrived,
#: `exception` included. This is a wider set than COMPLETED (370 rows vs 359),
#: so average delivery time and on-time rate are reported over different
#: populations by design. Each metric publishes its own denominator and sample
#: size so the difference is visible rather than inferred.
DELIVERED_AT_ALL = "count(*) FILTER (WHERE delivery_days IS NOT NULL)"


class Metric(str, Enum):
    TOTAL_ORDERS = "total_orders"
    ORDER_VOLUME = "order_volume"
    DELIVERED_ORDERS = "delivered_orders"
    DELAYED_ORDERS = "delayed_orders"
    ON_TIME_RATE = "on_time_rate"
    DELAY_RATE = "delay_rate"
    AVG_DELIVERY_DAYS = "avg_delivery_days"
    UNITS = "units"
    REVENUE = "revenue"


class Unit(str, Enum):
    COUNT = "count"
    RATE = "rate"
    DAYS = "days"
    CURRENCY = "currency"


@dataclass(frozen=True)
class MetricDefinition:
    key: Metric
    label: str
    expression: str
    unit: Unit
    definition: str
    #: SQL for the number of orders behind the value. Present only where a small
    #: population would make the figure misleading, which is what the
    #: sample-size guardrail keys off.
    sample_expression: str | None = None
    #: What that number counts, in words. Metric-specific because the
    #: populations differ: printing "completed orders" beside a count of
    #: arrivals names a different figure from the one shown, and a reviewer
    #: checking it against the completed population finds a mismatch.
    sample_label: str = "completed orders"

    @property
    def is_sample_sensitive(self) -> bool:
        return self.sample_expression is not None

    @property
    def is_additive(self) -> bool:
        """Whether adding this metric across buckets means anything.

        Counts and money add up. A rate or an average does not: summing twelve
        monthly delay rates yields 180%, which is not a fact about anything.
        """
        return self.unit in (Unit.COUNT, Unit.CURRENCY)


_DEFINITIONS: tuple[MetricDefinition, ...] = (
    MetricDefinition(
        key=Metric.TOTAL_ORDERS,
        label="Total orders",
        expression="count(*)",
        unit=Unit.COUNT,
        definition="Count of orders placed, all statuses included.",
    ),
    MetricDefinition(
        key=Metric.ORDER_VOLUME,
        label="Order volume",
        expression="count(*)",
        unit=Unit.COUNT,
        definition="Count of orders placed. Same measure as total orders, named "
        "for the charts that plot it over time or by dimension.",
    ),
    MetricDefinition(
        key=Metric.DELIVERED_ORDERS,
        label="Delivered orders",
        expression="count(*) FILTER (WHERE status = 'delivered')",
        unit=Unit.COUNT,
        definition="Orders the dataset marks delivered.",
    ),
    MetricDefinition(
        key=Metric.DELAYED_ORDERS,
        label="Delayed orders",
        expression="count(*) FILTER (WHERE is_late)",
        unit=Unit.COUNT,
        definition="Orders the dataset marks delayed. There is no promised-delivery "
        "or SLA column, so lateness is read from status rather than computed.",
    ),
    MetricDefinition(
        key=Metric.ON_TIME_RATE,
        label="On-time delivery rate",
        expression=f"count(*) FILTER (WHERE status = 'delivered')::numeric / NULLIF({COMPLETED}, 0)",
        unit=Unit.RATE,
        definition="Delivered ÷ (delivered + delayed). Excludes exception, "
        "in_transit and canceled orders from both sides of the ratio.",
        sample_expression=COMPLETED,
        sample_label="completed orders",
    ),
    MetricDefinition(
        key=Metric.DELAY_RATE,
        label="Delay rate",
        expression=f"count(*) FILTER (WHERE is_late)::numeric / NULLIF({COMPLETED}, 0)",
        unit=Unit.RATE,
        definition="Delayed ÷ (delivered + delayed).",
        sample_expression=COMPLETED,
        sample_label="completed orders",
    ),
    MetricDefinition(
        key=Metric.AVG_DELIVERY_DAYS,
        label="Average delivery time",
        expression="avg(delivery_days)",  # avg() already ignores NULLs
        unit=Unit.DAYS,
        definition="Mean days between order and delivery across every order "
        "that arrived, including exception deliveries. This is a wider "
        "population than the on-time rate beside it (370 orders vs 359); both "
        "report their own sample size so the difference is visible.",
        sample_expression=DELIVERED_AT_ALL,
        sample_label="orders with delivery dates",
    ),
    MetricDefinition(
        key=Metric.UNITS,
        label="Units",
        expression="sum(quantity)",
        unit=Unit.COUNT,
        definition="Total item quantity across matching orders.",
    ),
    MetricDefinition(
        key=Metric.REVENUE,
        label="Revenue",
        expression="sum(order_value_usd)",
        unit=Unit.CURRENCY,
        definition="Sum of order value in USD.",
    ),
)

DEFINITIONS: dict[Metric, MetricDefinition] = {d.key: d for d in _DEFINITIONS}


def definition_for(metric: Metric) -> MetricDefinition:
    return DEFINITIONS[metric]
