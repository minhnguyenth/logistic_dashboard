"""The routing contract between Gemini and the tools.

The wire model is deliberately flat: it uses the shipped enums, so an invented
metric is rejected at parse time, but avoids the `oneOf` + `discriminator` +
`$defs` shape that Gemini's schema documentation never confirms support for.
Validation converts it into the typed union the service routes on.
"""

import pytest
from pydantic import ValidationError

from backend.analytics.dimensions import Dimension, Granularity
from backend.analytics.metrics import Metric
from backend.orchestration.plan import (
    ClarificationRoute,
    ForecastRoute,
    InterpretedRoute,
    PlanError,
    QueryRoute,
    UnsupportedRoute,
    to_plan,
)


def test_a_query_route_becomes_a_shipped_query_spec():
    plan = to_plan(
        InterpretedRoute(route="query", metric=Metric.DELAY_RATE, dimension=Dimension.CARRIER)
    )

    assert isinstance(plan, QueryRoute)
    assert plan.query.metric is Metric.DELAY_RATE
    assert plan.query.dimension is Dimension.CARRIER


def test_query_filters_are_carried_into_the_spec():
    plan = to_plan(
        InterpretedRoute(
            route="query",
            metric=Metric.DELAYED_ORDERS,
            granularity=Granularity.WEEK,
            window="last_3_months",
            carrier=["DHL"],
        )
    )

    assert plan.query.granularity is Granularity.WEEK
    assert plan.query.filters.window.value == "last_3_months"
    assert plan.query.filters.carrier == ["DHL"]


def test_a_forecast_route_carries_target_and_horizon():
    plan = to_plan(
        InterpretedRoute(route="forecast", target_type="category", target="CRAYON", horizon=4)
    )

    assert isinstance(plan, ForecastRoute)
    assert (plan.target, plan.horizon) == ("CRAYON", 4)


def test_forecast_target_type_defaults_to_category():
    plan = to_plan(InterpretedRoute(route="forecast", target="PAPER"))

    assert plan.target_type == "category"


def test_clarification_and_unsupported_carry_their_reason():
    assert isinstance(
        to_plan(InterpretedRoute(route="clarification", reason="which metric?", options=["a"])),
        ClarificationRoute,
    )
    assert isinstance(
        to_plan(InterpretedRoute(route="unsupported", reason="no SLA column")), UnsupportedRoute
    )


@pytest.mark.parametrize(
    ("payload", "missing"),
    [
        ({"route": "query"}, "metric"),
        ({"route": "forecast"}, "target"),
        ({"route": "clarification"}, "reason"),
        ({"route": "unsupported"}, "reason"),
    ],
)
def test_a_route_missing_its_required_field_is_rejected(payload, missing):
    with pytest.raises(PlanError, match=missing):
        to_plan(InterpretedRoute(**payload))


def test_an_invented_metric_is_rejected_at_parse_time_not_by_a_later_check():
    with pytest.raises(ValidationError):
        InterpretedRoute(route="query", metric="sla_breach_rate")


def test_an_invented_dimension_is_rejected_at_parse_time():
    with pytest.raises(ValidationError):
        InterpretedRoute(route="query", metric=Metric.TOTAL_ORDERS, dimension="salesperson")


def test_sql_offered_by_the_model_has_nowhere_to_go():
    # There is no field that could carry a statement, so a model that tries is
    # rejected rather than partially honoured.
    with pytest.raises(ValidationError):
        InterpretedRoute(route="query", metric=Metric.TOTAL_ORDERS, sql="SELECT 1")


def test_the_wire_schema_avoids_constructs_gemini_does_not_document():
    schema = InterpretedRoute.model_json_schema()
    text = str(schema)

    assert "oneOf" not in text
    assert "discriminator" not in text


@pytest.mark.parametrize(
    "route", ["clarification", "unsupported"]
)
def test_model_prose_stating_a_figure_is_replaced(route):
    """Clarification and unsupported are the routes where nothing is computed,
    so any figure in the model's own words is fabricated by definition."""
    plan = to_plan(
        InterpretedRoute(route=route, reason="The on-time rate is 97.3% so this is fine.")
    )

    assert "97.3" not in plan.reason
    assert plan.reason


def test_model_prose_without_a_figure_is_kept():
    plan = to_plan(
        InterpretedRoute(route="unsupported", reason="The dataset has no cost column.")
    )

    assert plan.reason == "The dataset has no cost column."


def test_options_naming_a_figure_are_dropped_individually():
    plan = to_plan(
        InterpretedRoute(
            route="clarification",
            reason="Which measure did you mean?",
            options=["FedEx at 88.1%", "lowest delay rate"],
        )
    )

    assert plan.options == ["lowest delay rate"]
