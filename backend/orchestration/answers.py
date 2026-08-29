"""Answer text, written in Python from tool output.

The model never writes prose. If it did, the one place a number could be
invented would be the sentence the user actually reads — which would undo
"AI never computes" at the very last step.

Caveats are derived from what the tools returned, never authored. In
particular the low-confidence caveat keys on `ResultRow.low_confidence`, not on
"the top row differs from the headline": that is a proxy which happens to agree
today and would stop agreeing the moment sorting changes.
"""

from __future__ import annotations

from backend.analytics.metrics import Unit
from backend.analytics.spec import MIN_SAMPLE_SIZE, QueryResult, ResultRow
from backend.forecasting.tool import ForecastResult
from backend.orchestration.plan import ClarificationRoute, UnsupportedRoute


def format_value(value: float | None, unit: Unit) -> str:
    if value is None:
        return "no value"
    if unit is Unit.RATE:
        return f"{value * 100:.1f}%"
    if unit is Unit.DAYS:
        return f"{value:.2f} days"
    if unit is Unit.CURRENCY:
        return f"${value:,.0f}"
    return f"{value:,.0f}"


def _sample(row: ResultRow) -> str:
    return f" ({row.sample_size} completed orders)" if row.sample_size is not None else ""


def answer_for_query(result: QueryResult) -> str:
    explain = result.explainability
    unit = explain.unit
    rows = result.rows
    window = explain.resolved_window

    if not rows:
        return f"No orders match those filters between {window.start} and {window.end}."

    if explain.dimension is None and explain.granularity is None:
        return (
            f"{explain.metric_label} is {format_value(rows[0].value, unit)}"
            f"{_sample(rows[0])} for {window.start} to {window.end}."
        )

    if explain.granularity is not None:
        total = sum(row.value or 0 for row in rows)
        empty = sum(1 for row in rows if not row.value)
        sentence = (
            f"{explain.metric_label} by {explain.granularity.value} from {window.start} to "
            f"{window.end}: {format_value(total, unit)} across {len(rows)} "
            f"{explain.granularity.value}s."
        )
        if empty:
            sentence += f" {empty} of those {explain.granularity.value}s have none."
        return sentence

    superlative = "lowest" if result.spec.sort == "value_asc" else "highest"
    top = rows[0]
    headline = result.headline

    if headline is not None and top.low_confidence and headline.label != top.label:
        return (
            f"{headline.label} has the {superlative} {explain.metric_label.lower()} among groups "
            f"with at least {MIN_SAMPLE_SIZE} completed orders: "
            f"{format_value(headline.value, unit)}{_sample(headline)}. "
            f"{top.label} is {superlative} overall at {format_value(top.value, unit)}, but on only "
            f"{top.sample_size} completed orders, so it is marked low confidence."
        )

    subject = headline or top
    return (
        f"{subject.label} has the {superlative} {explain.metric_label.lower()} at "
        f"{format_value(subject.value, unit)}{_sample(subject)}, "
        f"across {len(rows)} {explain.dimension.value} groups."
    )


def caveats_for_query(result: QueryResult) -> list[str]:
    explain = result.explainability
    caveats: list[str] = []

    if any(row.low_confidence for row in result.rows):
        small = [r.label for r in result.rows if r.low_confidence]
        caveats.append(
            f"{len(small)} group(s) have fewer than {MIN_SAMPLE_SIZE} completed orders "
            f"({', '.join(small)}); they are shown but excluded from the headline answer."
        )

    if explain.truncated:
        caveats.append(
            f"Only the first {explain.row_limit} groups are shown; more exist."
        )

    if explain.granularity is not None:
        empty = sum(1 for row in result.rows if not row.value)
        if empty and empty >= len(result.rows) / 3:
            caveats.append(
                f"{empty} of {len(result.rows)} buckets have no orders, so the series is sparse "
                f"at {explain.granularity.value} granularity."
            )

    return caveats


def answer_for_forecast(result: ForecastResult) -> str:
    sentence = result.recommendation.text
    if result.fallback:
        return f"{result.fallback.reason} {sentence}"
    return sentence


def caveats_for_forecast(result: ForecastResult) -> list[str]:
    caveats = [
        f"Forecast by a trailing {result.window}-month moving average over "
        f"{result.horizon} months; it follows recent months rather than a fitted trend."
    ]
    if result.fallback:
        caveats.insert(
            0,
            f"{result.fallback.requested_target} appears in only "
            f"{result.fallback.observed_months} months, below the "
            f"{result.fallback.required_months} needed for a SKU-level forecast.",
        )
    return caveats


def answer_for_clarification(route: ClarificationRoute) -> str:
    if not route.options:
        return route.reason
    return f"{route.reason} Did you mean: {'; '.join(route.options)}?"


def answer_for_unsupported(route: UnsupportedRoute) -> str:
    return route.reason
