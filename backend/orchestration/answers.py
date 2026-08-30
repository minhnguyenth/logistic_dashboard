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

from backend.analytics.metrics import Unit, definition_for
from backend.analytics.spec import MIN_SAMPLE_SIZE, QueryResult, ResultRow

#: Naming every small group is noise once there are more than a handful.
MAX_NAMED_GROUPS = 5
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


def _sample(row: ResultRow, definition) -> str:
    """Name what the sample counts. `avg_delivery_days` counts arrivals, not
    completed orders, and saying otherwise points at a different figure."""
    if row.sample_size is None:
        return ""
    return f" ({row.sample_size} {definition.sample_label})"


def _describe_bucket(row: ResultRow, granularity: str) -> str:
    if row.bucket is None:
        return row.label
    return row.bucket.strftime("%Y-%m") if granularity in {"month", "quarter"} else row.bucket.isoformat()


def _time_series_answer(result: QueryResult) -> str:
    """Describe a series over time.

    Two traps here. With a dimension *and* a grain the rows are series x bucket,
    so counting rows counts neither. And a genuine 0.0% is a measurement, not a
    gap — only `None` means the bucket had nothing to measure.
    """
    explain = result.explainability
    rows = result.rows
    unit = explain.unit
    window = explain.resolved_window
    grain = explain.granularity.value
    definition = definition_for(explain.metric)

    buckets = len({row.bucket for row in rows if row.bucket is not None}) or len(rows)
    span = f"{buckets} {grain}s"
    if explain.dimension is not None:
        series = len({row.label for row in rows})
        span = f"{series} {explain.dimension.value} series across {span}"

    head = (
        f"{explain.metric_label} by {grain} from {window.start} to {window.end}, {span}"
    )

    if definition.is_additive:
        total = sum(row.value or 0 for row in rows)
        sentence = f"{head}: {format_value(total, unit)} in total."
    else:
        measured = [row for row in rows if row.value is not None]
        if measured:
            peak = max(measured, key=lambda row: row.value)
            low = min(measured, key=lambda row: row.value)
            bucket = _describe_bucket(peak, grain)
            where = f"{peak.label} in {bucket}" if explain.dimension is not None else f"in {bucket}"
            sentence = (
                f"{head}: {format_value(low.value, unit)} to "
                f"{format_value(peak.value, unit)}, highest {where}."
            )
        else:
            sentence = f"{head}: nothing to measure."

    # `is None` rather than falsiness: a rate of 0.0% is a real observation.
    missing = sum(1 for row in rows if row.value is None)
    if missing:
        sentence += f" {missing} of those have no data."
    return sentence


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
            f"{_sample(rows[0], definition_for(explain.metric))} "
            f"for {window.start} to {window.end}."
        )

    if explain.granularity is not None:
        return _time_series_answer(result)

    superlative = "lowest" if result.spec.sort == "value_asc" else "highest"
    top = rows[0]
    headline = result.headline
    definition = definition_for(explain.metric)
    sample_label = definition.sample_label

    if headline is not None and top.low_confidence and headline.label != top.label:
        return (
            f"{headline.label} has the {superlative} {explain.metric_label.lower()} among groups "
            f"with at least {MIN_SAMPLE_SIZE} {sample_label}: "
            f"{format_value(headline.value, unit)}{_sample(headline, definition)}. "
            f"{top.label} is {superlative} overall at {format_value(top.value, unit)}, but on only "
            f"{top.sample_size} {sample_label}, so it is marked low confidence."
        )

    subject = headline or top
    return (
        f"{subject.label} has the {superlative} {explain.metric_label.lower()} at "
        f"{format_value(subject.value, unit)}{_sample(subject, definition)}, "
        f"across {len(rows)} {explain.dimension.value} groups."
    )


def caveats_for_query(result: QueryResult) -> list[str]:
    """Caveats derived from the result, never authored.

    Three things this has to get right, each of which it previously got wrong:
    a measured 0.0% is not missing data; rows are series x bucket when both a
    dimension and a grain are present; and a time bucket is not a "group", so
    listing fifty-two week-start dates as groups is noise.
    """
    explain = result.explainability
    rows = result.rows
    grain = explain.granularity.value if explain.granularity else None
    caveats: list[str] = []

    low = [row for row in rows if row.low_confidence]
    if low:
        sample_label = definition_for(explain.metric).sample_label
        if explain.dimension is None and grain:
            caveats.append(
                f"{len(low)} of {len(rows)} {grain}s have fewer than {MIN_SAMPLE_SIZE} "
                f"{sample_label}, so per-{grain} figures move on very few orders."
            )
        else:
            names = sorted({row.label for row in low})
            shown = ", ".join(names[:MAX_NAMED_GROUPS])
            extra = len(names) - MAX_NAMED_GROUPS
            more = f" and {extra} more" if extra > 0 else ""
            caveats.append(
                f"{len(names)} group(s) have fewer than {MIN_SAMPLE_SIZE} {sample_label} "
                f"({shown}{more}); they are shown but excluded from the headline answer."
            )

    if explain.truncated:
        caveats.append(f"Only the first {explain.row_limit} groups are shown; more exist.")

    if grain:
        definition = definition_for(explain.metric)
        buckets = len({row.bucket for row in rows if row.bucket is not None}) or len(rows)
        unit_label = "series points" if explain.dimension is not None else f"{grain}s"
        population = len(rows) if explain.dimension is not None else buckets

        # What counts as sparse depends on the metric. For a count, a run of
        # zeros *is* the sparsity — seven quiet weeks is the point. For a rate,
        # zero means orders completed and none were late, which is a
        # measurement; only a NULL means there was nothing to measure.
        if definition.is_additive:
            quiet = sum(1 for row in rows if row.value == 0)
            if quiet and quiet >= population / 3:
                caveats.append(
                    f"{quiet} of {population} {unit_label} had no "
                    f"{explain.metric_label.lower()}, so the series is sparse at {grain} "
                    f"granularity."
                )
        else:
            missing = sum(1 for row in rows if row.value is None)
            if missing and missing >= population / 3:
                caveats.append(
                    f"{missing} of {population} {unit_label} have no data, so the series is "
                    f"sparse at {grain} granularity."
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
