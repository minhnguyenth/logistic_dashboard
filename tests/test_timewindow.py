"""Relative date resolution against the dataset anchor.

The data ends 2025-12-30 while the wall clock is far past it, so "last month"
must resolve against the dataset, not today, or every relative query returns
nothing.
"""

from datetime import date

import pytest

from backend.analytics.timewindow import (
    DatasetBounds,
    RelativeWindow,
    resolve_window,
    subtract_months,
)

BOUNDS = DatasetBounds(first_order_date=date(2025, 1, 1), last_order_date=date(2025, 12, 30))


def test_last_month_resolves_to_december_2025_not_the_current_month():
    window = resolve_window(RelativeWindow.LAST_MONTH, BOUNDS)

    assert window.start == date(2025, 12, 1)
    assert window.end == date(2025, 12, 30)


def test_last_three_months_ends_at_the_anchor():
    window = resolve_window(RelativeWindow.LAST_3_MONTHS, BOUNDS)

    assert window.start == date(2025, 10, 1)
    assert window.end == date(2025, 12, 30)


def test_all_time_spans_the_whole_dataset():
    window = resolve_window(RelativeWindow.ALL_TIME, BOUNDS)

    assert window.start == BOUNDS.first_order_date
    assert window.end == BOUNDS.last_order_date


def test_window_reports_the_anchor_it_resolved_against():
    # Surfaced in every response so a reviewer can reconcile the numbers.
    assert resolve_window(RelativeWindow.LAST_MONTH, BOUNDS).anchor == date(2025, 12, 30)


@pytest.mark.parametrize(
    ("start", "months", "expected"),
    [
        (date(2025, 12, 30), 1, date(2025, 11, 30)),
        (date(2025, 12, 30), 3, date(2025, 9, 30)),
        (date(2025, 12, 30), 12, date(2024, 12, 30)),
        (date(2025, 3, 31), 1, date(2025, 2, 28)),   # clamps to a shorter month
        (date(2024, 3, 31), 1, date(2024, 2, 29)),   # leap year
    ],
)
def test_subtract_months_clamps_to_the_end_of_shorter_months(start, months, expected):
    assert subtract_months(start, months) == expected
