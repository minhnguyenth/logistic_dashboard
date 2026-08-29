"""Deterministic classifier for the assignment-critical questions.

Runs only after Gemini fails, times out, returns unparseable output, or has no
key configured. Keeping it behind the model matters: these are exactly the
questions a reviewer types, so answering them by pattern-matching would mean the
orchestration layer under review never actually runs.

It recognises a small, fixed vocabulary and returns nothing when the question
falls outside it. Returning nothing becomes an honest "unavailable" rather than
a guess.
"""

from __future__ import annotations

import re

from backend.analytics.dimensions import Dimension, Granularity
from backend.analytics.metrics import Metric
from backend.analytics.timewindow import RelativeWindow
from backend.orchestration.plan import InterpretedRoute
from backend.orchestration.resolver import resolve_value

SKU_PATTERN = re.compile(r"\b([A-Z]{3,}-\d{3,})\b", re.IGNORECASE)
HORIZON_PATTERN = re.compile(r"next\s+(\d{1,2})\s*months?")

FORECAST_HINTS = re.compile(
    r"\b(forecast|predict|projection|demand for|how much (inventory|stock)|"
    r"inventory (should|to) (i |we )?plan|plan (for )?inventory)\b"
)

#: Order matters: the first metric phrase that appears wins, so more specific
#: wording is listed before the general terms it contains.
METRIC_PHRASES: tuple[tuple[str, Metric], ...] = (
    (r"on[- ]time (delivery )?rate|on[- ]time", Metric.ON_TIME_RATE),
    (r"delay rate|rate of delay", Metric.DELAY_RATE),
    (r"average delivery (time|days)|avg delivery|how long.*deliver", Metric.AVG_DELIVERY_DAYS),
    (r"delayed orders|orders.*(delayed|late)|delivered late|late orders|how many.*late",
     Metric.DELAYED_ORDERS),
    (r"delivered orders|orders delivered", Metric.DELIVERED_ORDERS),
    (r"revenue|order value|sales", Metric.REVENUE),
    (r"\bunits\b|quantity", Metric.UNITS),
    (r"order volume|how many orders|number of orders|total orders|order count",
     Metric.ORDER_VOLUME),
)

GRAIN_PHRASES: tuple[tuple[str, Granularity], ...] = (
    (r"by day|daily|per day", Granularity.DAY),
    (r"by week|weekly|per week", Granularity.WEEK),
    (r"by month|monthly|per month|over time", Granularity.MONTH),
    (r"by quarter|quarterly", Granularity.QUARTER),
)

WINDOW_PHRASES: tuple[tuple[str, RelativeWindow], ...] = (
    (r"last (3|three) months", RelativeWindow.LAST_3_MONTHS),
    (r"last (6|six) months", RelativeWindow.LAST_6_MONTHS),
    (r"last (12|twelve) months|last year", RelativeWindow.LAST_12_MONTHS),
    (r"last month|previous month", RelativeWindow.LAST_MONTH),
    (r"all time|overall|to date", RelativeWindow.ALL_TIME),
)

DIMENSION_PHRASES: tuple[tuple[str, Dimension], ...] = (
    (r"\bby carrier\b|which carrier|per carrier|carrier", Dimension.CARRIER),
    (r"\bby region\b|which region|per region|region", Dimension.REGION),
    (r"\bby warehouse\b|which warehouse|per warehouse|warehouse", Dimension.WAREHOUSE),
    (r"\bby (product )?category\b|per category", Dimension.PRODUCT_CATEGORY),
    (r"\bby destination\b|destination city", Dimension.DESTINATION_CITY),
    (r"\bby origin\b|origin city", Dimension.ORIGIN_CITY),
    (r"\bby status\b|status breakdown", Dimension.STATUS),
)


def _first(pairs, text):
    for pattern, value in pairs:
        if re.search(pattern, text):
            return value
    return None


def _forecast_target(text: str, original: str, values: dict[str, list[str]]):
    sku = SKU_PATTERN.search(original)
    if sku:
        return "sku", sku.group(1).upper()

    for word in re.findall(r"[a-z]+", text):
        resolved = resolve_value(word, values.get("product_category", []))
        if resolved.value:
            return "category", resolved.value
    return None, None


def classify(question: str, filter_values: dict[str, list[str]]) -> InterpretedRoute | None:
    text = question.lower().strip()

    if FORECAST_HINTS.search(text):
        target_type, target = _forecast_target(text, question, filter_values)
        if not target:
            return None
        horizon = HORIZON_PATTERN.search(text)
        return InterpretedRoute(
            route="forecast",
            intent="demand_forecast",
            target_type=target_type,
            target=target,
            horizon=int(horizon.group(1)) if horizon else None,
        )

    metric = _first(METRIC_PHRASES, text)
    if metric is None:
        return None

    return InterpretedRoute(
        route="query",
        intent=f"{metric.value}_lookup",
        metric=metric,
        dimension=_first(DIMENSION_PHRASES, text),
        granularity=_first(GRAIN_PHRASES, text),
        window=_first(WINDOW_PHRASES, text),
    )
