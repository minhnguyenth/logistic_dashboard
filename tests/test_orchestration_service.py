"""End-to-end orchestration against the real dataset.

No Gemini key is configured in tests, so these exercise the deterministic
fallback path — which is exactly what must keep working when the model is
unreachable. The Gemini path is covered separately with a fake client.
"""

import pytest

from backend.analytics.query_tool import distinct_filter_values
from backend.analytics.spec import Filters
from backend.analytics.timewindow import RelativeWindow
from backend.orchestration.service import ask


@pytest.fixture(scope="module")
def values(db):
    return distinct_filter_values(db)


def answer(db, values, question, **kwargs):
    return ask(question, db, filter_values=values, **kwargs)


class FakeClient:
    def __init__(self, payload):
        self.payload = payload

    def generate_json(self, *, system, question):
        return self.payload


# --- the six assignment-critical questions -------------------------------


def test_which_carrier_has_the_highest_delay_rate(db, values):
    response = answer(db, values, "Which carrier has the highest delay rate?")

    assert response.orchestration.tool == "query"
    assert response.query.headline.label == "USPS"
    # The raw leader is named but not presented as the answer.
    assert "USPS" in response.answer
    assert "GLS" in response.answer and "low confidence" in response.answer


def test_delayed_orders_by_week_for_the_last_three_months(db, values):
    response = answer(db, values, "Show delayed orders by week for the last 3 months")
    window = response.query.explainability.resolved_window

    assert response.query.explainability.granularity.value == "week"
    assert (str(window.start), str(window.end)) == ("2025-10-01", "2025-12-30")
    assert any("sparse" in caveat for caveat in response.caveats)


def test_how_many_orders_were_delivered_late_last_month(db, values):
    response = answer(db, values, "How many orders were delivered late last month?")
    window = response.query.explainability.resolved_window

    assert (str(window.start), str(window.end)) == ("2025-12-01", "2025-12-30")
    assert response.query.rows[0].value is not None


def test_predict_demand_for_a_category(db, values):
    response = answer(db, values, "Predict demand for CRAYON for the next 4 months")

    assert response.orchestration.tool == "forecast"
    assert response.forecast.resolved_target == "CRAYON"
    assert len(response.forecast.forecast) == 4
    assert "units of CRAYON" in response.answer


def test_how_much_inventory_should_i_plan(db, values):
    response = answer(db, values, "How much inventory should I plan for STICKER?")

    assert response.forecast.resolved_target == "STICKER"
    assert "Plan about" in response.answer


def test_predict_demand_for_a_sku_falls_back_and_says_so(db, values):
    response = answer(db, values, "Predict demand for SKU CRAYON-0008")

    assert response.forecast.resolved_target == "CRAYON"
    assert "CRAYON-0008" in response.answer
    assert any("CRAYON-0008" in caveat for caveat in response.caveats)


# --- guards ---------------------------------------------------------------


def test_an_sla_question_is_unsupported_before_any_computation(db, values):
    response = answer(db, values, "Which carrier violated SLA most often?")

    assert response.orchestration.route == "unsupported"
    assert response.orchestration.source == "guard"
    assert response.query is None and response.forecast is None


def test_a_vague_question_asks_instead_of_choosing_a_metric(db, values):
    response = answer(db, values, "Who is the best carrier?")

    assert response.orchestration.route == "clarification"
    assert "delay rate" in response.answer


def test_a_question_outside_the_supported_shapes_says_so(db, values):
    response = answer(db, values, "Which warehouse should we close next quarter?")

    assert response.orchestration.route == "unsupported"
    assert "could not interpret" in response.answer.lower()


def test_an_unmatchable_filter_value_asks_rather_than_returning_zero(db, values):
    fake = FakeClient('{"route":"query","metric":"total_orders","carrier":["Yodel"]}')
    response = answer(db, values, "How many orders did Yodel deliver?", client=fake)

    assert response.orchestration.route == "clarification"
    assert "Yodel" in response.answer


# --- the Gemini path ------------------------------------------------------


def test_a_valid_model_route_is_executed_and_marked_as_gemini(db, values):
    fake = FakeClient('{"route":"query","metric":"on_time_rate"}')
    response = answer(db, values, "What is the on-time rate?", client=fake)

    assert response.orchestration.source == "gemini"
    assert round(response.query.rows[0].value * 100, 2) == 84.68


def test_model_wording_for_a_carrier_is_resolved_to_the_stored_value(db, values):
    fake = FakeClient('{"route":"query","metric":"total_orders","carrier":["federal express"]}')
    response = answer(db, values, "How many orders went via Federal Express?", client=fake)

    assert response.orchestration.structured_input["filters"]["carrier"] == ["FedEx"]
    assert response.query.rows[0].value == 89


def test_a_model_failure_degrades_to_the_classifier_and_says_so(db, values):
    class Broken:
        def generate_json(self, *, system, question):
            raise RuntimeError("503 upstream unavailable")

    response = answer(db, values, "Which carrier has the highest delay rate?", client=Broken())

    assert response.orchestration.source == "fallback"
    assert any("Gemini" in note for note in response.orchestration.notes)
    assert response.query.headline.label == "USPS"


# --- filter inheritance ---------------------------------------------------


def test_dashboard_filters_are_inherited_and_reported(db, values):
    response = answer(
        db, values, "How many orders were there?", dashboard_filters=Filters(region=["UK"])
    )

    assert response.orchestration.inherited_filters["region"] == ["UK"]
    assert response.query.rows[0].value == 54


def test_the_question_overrides_a_conflicting_dashboard_filter(db, values):
    fake = FakeClient('{"route":"query","metric":"total_orders","region":["EU"]}')
    response = answer(
        db, values, "How many orders in Europe?", dashboard_filters=Filters(region=["UK"]),
        client=fake,
    )

    assert response.query.rows[0].value == 81
    assert any("overrides" in override for override in response.orchestration.overrides)


def test_a_forecast_ignores_carrier_and_the_dashboard_date_range(db, values):
    response = answer(
        db,
        values,
        "Forecast demand for PAPER",
        dashboard_filters=Filters(carrier=["DHL"], window=RelativeWindow.LAST_MONTH),
    )

    assert response.forecast.history[0].month.isoformat() == "2025-01-01"
    assert set(response.orchestration.ignored) == {"carrier", "date range"}


def test_a_category_mislabelled_as_a_sku_is_still_forecast(db, values):
    # Observed from the real model: asked to forecast CRAYON it returned
    # target_type="sku". The SKU lookup would 404 on an answerable question.
    fake = FakeClient('{"route":"forecast","target_type":"sku","target":"CRAYON","horizon":4}')
    response = answer(db, values, "Predict demand for CRAYON", client=fake)

    assert response.forecast.resolved_target_type == "category"
    assert response.forecast.resolved_target == "CRAYON"
    assert response.forecast.fallback is None


def test_a_genuine_sku_is_still_treated_as_one(db, values):
    fake = FakeClient('{"route":"forecast","target_type":"sku","target":"CRAYON-0008"}')
    response = answer(db, values, "Predict demand for SKU CRAYON-0008", client=fake)

    assert response.forecast.fallback.requested_target == "CRAYON-0008"


def test_an_exhausted_quota_is_not_reported_as_a_missing_key(db, values):
    class Throttled:
        def generate_json(self, *, system, question):
            raise RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded for free tier")

    response = answer(db, values, "Which carrier has the highest delay rate?", client=Throttled())
    note = " ".join(response.orchestration.notes)

    assert response.orchestration.degraded == "quota_exhausted"
    assert "quota is exhausted" in note
    assert "API key" not in note
    assert response.query.headline.label == "USPS"


def test_a_missing_key_says_so_exactly(db, values):
    response = answer(db, values, "Which carrier has the highest delay rate?", client=None)

    assert response.orchestration.degraded == "no_api_key"
    assert "No Gemini API key is configured" in " ".join(response.orchestration.notes)


def test_a_timeout_is_reported_as_a_timeout(db, values):
    class Slow:
        def generate_json(self, *, system, question):
            raise TimeoutError("deadline exceeded")

    response = answer(db, values, "Which carrier has the highest delay rate?", client=Slow())

    assert response.orchestration.degraded == "timeout"
    assert "took too long" in " ".join(response.orchestration.notes)


def test_an_unanswerable_question_names_the_quota_in_the_answer_itself(db, values):
    """The note is not enough.

    With the quota gone and a question the classifier cannot handle, the
    prominent answer previously read "I could not interpret that question right
    now" — which a user reads as a broken app rather than a spent quota.
    """
    class Throttled:
        def generate_json(self, *, system, question):
            raise RuntimeError("429 RESOURCE_EXHAUSTED quota exceeded")

    response = answer(
        db, values, "Which warehouse should we close next quarter?", client=Throttled()
    )

    assert "quota is exhausted" in response.answer
    assert "Dashboard, Data and Forecast tabs are unaffected" in response.answer
    assert response.orchestration.degraded == "quota_exhausted"
