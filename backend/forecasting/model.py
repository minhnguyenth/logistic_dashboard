"""Trailing moving average.

Chosen over regression because the dataset holds twelve monthly points per
category. A trend line fitted to twelve noisy observations mostly reports the
noise, and this dataset's first month is a generation artefact — 233 units
against a ~90-unit monthly mean — steep enough to drag a regression toward
zero. A trailing window simply never sees it.

Each forecast month feeds the next window, so a four-month horizon converges on
the recent mean rather than repeating one number.
"""

from __future__ import annotations

DEFAULT_WINDOW = 3


def moving_average_forecast(
    history: list[float], *, horizon: int, window: int = DEFAULT_WINDOW
) -> list[float]:
    if horizon <= 0:
        return []
    if not history:
        return [0.0] * horizon

    series = list(history)
    forecast: list[float] = []
    for _ in range(horizon):
        recent = series[-window:]
        value = max(0.0, sum(recent) / len(recent))
        forecast.append(value)
        series.append(value)
    return forecast
