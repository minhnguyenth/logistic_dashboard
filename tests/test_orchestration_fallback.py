"""Rule-based classifier for the assignment-critical questions.

This runs only when Gemini fails, times out, returns invalid JSON, or has no
key. It is resilience, not a bypass: the normal path exercises the model.
"""

import pytest

from backend.analytics.dimensions import Dimension, Granularity
from backend.analytics.metrics import Metric
from backend.orchestration.fallback import classify

VALUES = {
    "carrier": ["DHL", "FedEx", "USPS"],
    "region": ["EU", "UK", "US-E"],
    "product_category": ["BOOK", "CRAYON", "PAPER", "STICKER"],
    "warehouse": ["LON-FC1"],
}


def route_for(question: str):
    return classify(question, VALUES)


def test_highest_delay_rate_by_carrier():
    route = route_for("Which carrier has the highest delay rate?")

    assert route.route == "query"
    assert route.metric is Metric.DELAY_RATE
    assert route.dimension is Dimension.CARRIER


def test_delayed_orders_by_week_for_the_last_three_months():
    route = route_for("Show delayed orders by week for the last 3 months")

    assert route.metric is Metric.DELAYED_ORDERS
    assert route.granularity is Granularity.WEEK
    assert route.window.value == "last_3_months"


def test_orders_delivered_late_last_month():
    route = route_for("How many orders were delivered late last month?")

    assert route.metric is Metric.DELAYED_ORDERS
    assert route.window.value == "last_month"
    assert route.granularity is None


def test_predict_demand_for_a_category():
    route = route_for("Predict demand for CRAYON for the next 4 months")

    assert route.route == "forecast"
    assert (route.target_type, route.target, route.horizon) == ("category", "CRAYON", 4)


def test_inventory_planning_is_a_forecast():
    route = route_for("How much inventory should I plan for STICKER?")

    assert route.route == "forecast"
    assert route.target == "STICKER"


def test_predict_demand_for_a_sku():
    route = route_for("Predict demand for SKU CRAYON-0008")

    assert route.route == "forecast"
    assert (route.target_type, route.target) == ("sku", "CRAYON-0008")


def test_category_wording_is_resolved_not_matched_literally():
    route = route_for("forecast demand for crayons")

    assert route.target == "CRAYON"


def test_horizon_defaults_when_the_question_does_not_give_one():
    assert route_for("Forecast demand for PAPER").horizon is None


def test_a_question_outside_the_rules_is_not_guessed_at():
    assert route_for("Which warehouse should we close next quarter?") is None


def test_on_time_rate_is_recognised():
    route = route_for("What is the on-time delivery rate?")

    assert route.metric is Metric.ON_TIME_RATE
    assert route.dimension is None


def test_order_volume_over_time():
    route = route_for("Show order volume by month")

    assert route.metric is Metric.ORDER_VOLUME
    assert route.granularity is Granularity.MONTH


@pytest.mark.parametrize("dimension", ["carrier", "region", "warehouse"])
def test_grouping_words_map_to_their_dimension(dimension):
    route = route_for(f"average delivery time by {dimension}")

    assert route.metric is Metric.AVG_DELIVERY_DAYS
    assert route.dimension.value == dimension


def test_a_forecast_without_a_target_asks_which_category():
    """"How much inventory should I plan?" is one of the assignment's own
    examples. The intent is clear and only the target is missing, so the
    classifier asks rather than reporting the question as uninterpretable."""
    route = route_for("How much inventory should I plan?")

    assert route.route == "clarification"
    assert "product category" in route.reason
    assert "CRAYON" in route.options
