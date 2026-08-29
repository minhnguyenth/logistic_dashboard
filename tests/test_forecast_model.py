"""The forecasting model itself — no database, no HTTP."""

import pytest

from backend.forecasting.model import moving_average_forecast


def test_first_forecast_is_the_mean_of_the_trailing_window():
    assert moving_average_forecast([10, 20, 30], horizon=1, window=3) == [20.0]


def test_each_forecast_feeds_the_next_window():
    # F1 = mean(10,20,30) = 20; F2 = mean(20,30,20) = 23.33; F3 = mean(30,20,23.33) = 24.44
    forecast = moving_average_forecast([10, 20, 30], horizon=3, window=3)

    assert [round(value, 2) for value in forecast] == [20.0, 23.33, 24.44]


def test_only_the_trailing_window_is_used_so_older_spikes_cannot_distort_it():
    # A large first month is excluded by a trailing 3-month window.
    with_spike = moving_average_forecast([500, 10, 20, 30], horizon=1, window=3)

    assert with_spike == moving_average_forecast([10, 20, 30], horizon=1, window=3)


def test_uses_whatever_history_exists_when_it_is_shorter_than_the_window():
    assert moving_average_forecast([10, 20], horizon=1, window=3) == [15.0]


def test_returns_zeros_when_there_is_no_history():
    assert moving_average_forecast([], horizon=3, window=3) == [0.0, 0.0, 0.0]


def test_never_forecasts_a_negative_quantity():
    assert all(value >= 0 for value in moving_average_forecast([0, 0, 0], horizon=4, window=3))


@pytest.mark.parametrize("horizon", [1, 4, 12])
def test_returns_exactly_the_requested_horizon(horizon):
    assert len(moving_average_forecast([5, 6, 7], horizon=horizon, window=3)) == horizon
