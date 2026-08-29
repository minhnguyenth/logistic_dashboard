"""Dates resolved against the dataset, never against the wall clock.

The dataset ends 2025-12-30. Resolving "last month" against today returns an
empty window and a confidently wrong answer, so every relative phrase resolves
against the anchor — `max(order_date)` — and every response reports the
absolute window it produced.
"""

from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date
from enum import Enum


class RelativeWindow(str, Enum):
    LAST_MONTH = "last_month"
    LAST_3_MONTHS = "last_3_months"
    LAST_6_MONTHS = "last_6_months"
    LAST_12_MONTHS = "last_12_months"
    ALL_TIME = "all_time"


_MONTHS = {
    RelativeWindow.LAST_MONTH: 1,
    RelativeWindow.LAST_3_MONTHS: 3,
    RelativeWindow.LAST_6_MONTHS: 6,
    RelativeWindow.LAST_12_MONTHS: 12,
}


@dataclass(frozen=True)
class DatasetBounds:
    first_order_date: date
    last_order_date: date

    @property
    def anchor(self) -> date:
        return self.last_order_date


@dataclass(frozen=True)
class DateRange:
    start: date
    end: date
    anchor: date
    label: str


def subtract_months(value: date, months: int) -> date:
    """Shift back by whole months, clamping to the target month's last day."""
    total = value.year * 12 + (value.month - 1) - months
    year, month = divmod(total, 12)
    month += 1
    return date(year, month, min(value.day, calendar.monthrange(year, month)[1]))


def resolve_window(window: RelativeWindow, bounds: DatasetBounds) -> DateRange:
    """Turn a relative phrase into an absolute, inclusive date range."""
    anchor = bounds.anchor

    if window is RelativeWindow.ALL_TIME:
        return DateRange(
            start=bounds.first_order_date,
            end=anchor,
            anchor=anchor,
            label="the full dataset",
        )

    months = _MONTHS[window]
    # +1 day so the window is inclusive on both ends: 3 months back from
    # 2025-12-30 is 2025-09-30, and the window starts the day after.
    start = _day_after(subtract_months(anchor, months))
    return DateRange(
        start=start,
        end=anchor,
        anchor=anchor,
        label=f"the {months} month{'s' if months > 1 else ''} ending {anchor.isoformat()}",
    )


def _day_after(value: date) -> date:
    return date.fromordinal(value.toordinal() + 1)
