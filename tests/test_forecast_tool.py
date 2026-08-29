"""Forecasting Tool against the real dataset."""

from datetime import date

import pytest

from backend.forecasting.tool import (
    DEFAULT_BUFFER_PCT,
    DEFAULT_HORIZON,
    MAX_HORIZON,
    MIN_SKU_MONTHS,
    ForecastTargetNotFound,
    run_forecast,
)


def forecast(db, **kwargs):
    return run_forecast(db, **{"target_type": "category", "target": "CRAYON", **kwargs})


def test_category_forecast_returns_four_future_months_by_default(db):
    result = forecast(db)

    assert len(result.forecast) == DEFAULT_HORIZON
    assert result.forecast[0].month == date(2026, 1, 1)
    assert result.forecast[-1].month == date(2026, 4, 1)


def test_history_is_zero_filled_across_the_whole_dataset(db):
    result = forecast(db, target="BOOK")

    assert len(result.history) == 12
    assert result.history[0].month == date(2025, 1, 1)
    assert all(point.quantity >= 0 for point in result.history)


def test_first_forecast_is_the_mean_of_the_last_three_months(db):
    result = forecast(db)
    trailing = [point.quantity for point in result.history[-3:]]

    assert round(result.forecast[0].forecast_quantity, 2) == round(sum(trailing) / 3, 2)


def test_recommendation_applies_the_buffer(db):
    result = forecast(db, buffer_pct=20)
    first = result.forecast[0]

    assert first.recommended_inventory == pytest.approx(first.forecast_quantity * 1.2)
    assert first.buffer_units == pytest.approx(first.forecast_quantity * 0.2)


def test_recommendation_totals_the_horizon(db):
    result = forecast(db)

    assert result.recommendation.total_forecast == pytest.approx(
        sum(p.forecast_quantity for p in result.forecast)
    )
    assert result.recommendation.total_recommended == pytest.approx(
        sum(p.recommended_inventory for p in result.forecast)
    )
    assert result.recommendation.buffer_pct == DEFAULT_BUFFER_PCT


def test_a_sku_request_falls_back_to_its_category(db):
    result = run_forecast(db, target_type="sku", target="CRAYON-0008")

    assert result.requested_target == "CRAYON-0008"
    assert result.resolved_target == "CRAYON"
    assert result.resolved_target_type == "category"
    assert result.fallback is not None
    assert result.fallback.observed_months < MIN_SKU_MONTHS


def test_the_fallback_is_stated_in_the_methodology_not_just_a_flag(db):
    result = run_forecast(db, target_type="sku", target="CRAYON-0008")

    assert "CRAYON-0008" in result.methodology
    assert "CRAYON" in result.methodology


def test_a_category_forecast_carries_no_fallback(db):
    assert forecast(db).fallback is None


def test_horizon_is_capped(db):
    with pytest.raises(ValueError, match="horizon"):
        forecast(db, horizon=MAX_HORIZON + 1)


def test_an_unknown_target_is_reported_rather_than_silently_empty(db):
    with pytest.raises(ForecastTargetNotFound, match="NOT-A-CATEGORY"):
        forecast(db, target="NOT-A-CATEGORY")


def test_methodology_names_the_method_window_and_horizon(db):
    methodology = forecast(db).methodology

    assert "moving average" in methodology.lower()
    assert "3" in methodology
    assert str(DEFAULT_HORIZON) in methodology


def test_forecast_never_goes_negative(db):
    result = forecast(db, horizon=MAX_HORIZON)

    assert all(point.forecast_quantity >= 0 for point in result.forecast)


def test_a_sku_with_enough_history_is_forecast_on_its_own(db):
    """The only path that produces a genuine SKU-level forecast.

    No SKU in this dataset reaches the real six-month threshold — the busiest
    appears in three — so the branch is unreachable without lowering it. Left
    untested it would be the ticket's headline capability with no coverage.
    """
    result = run_forecast(db, target_type="sku", target="CRAYON-0008", min_sku_months=1)

    assert result.resolved_target_type == "sku"
    assert result.resolved_target == "CRAYON-0008"
    assert result.fallback is None
    assert len(result.history) == 12


@pytest.mark.parametrize("target", ["crayon", "CRAYON", "Crayon"])
def test_category_matching_ignores_case(db, target):
    result = run_forecast(db, target_type="category", target=target)

    assert result.resolved_target == "CRAYON"


def test_sku_matching_ignores_case_and_reports_the_canonical_name(db):
    result = run_forecast(db, target_type="sku", target="crayon-0008")

    assert result.fallback.requested_target == "CRAYON-0008"


def test_buffer_beyond_the_cap_is_rejected_by_the_tool_not_only_the_route(db):
    # Ticket 6 calls run_forecast directly, so the HTTP bounds are not enough.
    with pytest.raises(ValueError, match="buffer_pct"):
        forecast(db, buffer_pct=5000)


def test_negative_buffer_is_rejected(db):
    with pytest.raises(ValueError, match="buffer_pct"):
        forecast(db, buffer_pct=-1)
