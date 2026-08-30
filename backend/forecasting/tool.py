"""Forecasting Tool.

Deterministic and callable without the language model — the Forecast tab drives
it directly, and ticket 6's AI layer will route to this same function. Nothing
about the forecast depends on the LLM being reachable.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

import psycopg
from pydantic import BaseModel

from backend.analytics.spec import ResolvedWindow
from backend.forecasting.model import DEFAULT_WINDOW, moving_average_forecast
from backend.forecasting.series import (
    MonthPoint,
    add_months,
    dataset_month_span,
    monthly_quantity,
    sku_profile,
)

DEFAULT_HORIZON = 4
MAX_HORIZON = 12
DEFAULT_BUFFER_PCT = 15.0
MAX_BUFFER_PCT = 100.0

#: A SKU needs this many months with orders before it is forecast on its own.
#: In this dataset no SKU reaches it — 355 SKUs across 400 orders, the busiest
#: appearing in three months — so every SKU request falls back to its category.
MIN_SKU_MONTHS = 6

TargetType = Literal["category", "sku"]


class ForecastTargetNotFound(LookupError):
    pass


class HistoryPoint(BaseModel):
    month: date
    quantity: float


class ForecastPoint(BaseModel):
    month: date
    forecast_quantity: float
    buffer_units: float
    recommended_inventory: float


class Fallback(BaseModel):
    requested_target: str
    observed_months: int
    required_months: int
    reason: str


class ForecastExplainability(BaseModel):
    """The same account of itself that every query result gives.

    A forecast has filters, a metric, a dimension and a computation path just as
    a query does; publishing them only as prose left this the one surface a
    reviewer could not inspect the way they inspect the rest.
    """

    metric: str = "monthly_quantity"
    metric_label: str = "Monthly order quantity"
    metric_definition: str
    dimension: str
    target: str
    training_window: ResolvedWindow
    filters_applied: dict[str, list[str]]
    ignored_filters: list[str]
    query_plan: list[str]
    history_points: int
    forecast_points: int


class ForecastChartConfig(BaseModel):
    """How to draw a forecast. Fixed, not selected.

    Unlike the Query Tool, there is no chart choice to make here: a forecast is
    always observed-versus-projected over time. It ships as a descriptor anyway
    so any consumer — the Forecast tab today, ticket 6's Ask AI panel next — is
    told the shape rather than assuming it.
    """

    chart_type: Literal["line"] = "line"
    x: str = "month"
    y: str = "quantity"
    series: str = "observed_vs_forecast"


class Recommendation(BaseModel):
    buffer_pct: float
    total_forecast: float
    total_recommended: float
    text: str


class ForecastResult(BaseModel):
    requested_target: str
    requested_target_type: TargetType
    resolved_target: str
    resolved_target_type: TargetType
    horizon: int
    window: int
    method: str
    history: list[HistoryPoint]
    forecast: list[ForecastPoint]
    recommendation: Recommendation
    methodology: str
    fallback: Fallback | None = None
    chart: ForecastChartConfig = ForecastChartConfig()
    explainability: ForecastExplainability


def _series(
    connection: psycopg.Connection,
    span: tuple[date, date],
    *,
    category: str | None = None,
    sku: str | None = None,
) -> tuple[str, list[MonthPoint]]:
    found = monthly_quantity(connection, span, category=category, sku=sku)
    if found is None:
        kind, value = ("product category", category) if category else ("SKU", sku)
        raise ForecastTargetNotFound(f"No {kind} named {value!r}")
    return found


def _resolve(
    connection: psycopg.Connection,
    span: tuple[date, date],
    target_type: TargetType,
    target: str,
    min_sku_months: int,
) -> tuple[TargetType, str, list[MonthPoint], Fallback | None]:
    if target_type == "category":
        canonical, history = _series(connection, span, category=target)
        return "category", canonical, history, None

    profile = sku_profile(connection, target)
    if profile is None:
        raise ForecastTargetNotFound(f"No SKU named {target!r}")

    if profile.observed_months >= min_sku_months:
        _, history = _series(connection, span, sku=profile.canonical)
        return "sku", profile.canonical, history, None

    fallback = Fallback(
        requested_target=profile.canonical,
        observed_months=profile.observed_months,
        required_months=min_sku_months,
        reason=(
            f"{profile.canonical} has orders in {profile.observed_months} of the dataset's "
            f"months, below the {min_sku_months} needed for a SKU-level forecast. Forecasting "
            f"its product category, {profile.category}, instead."
        ),
    )
    canonical, history = _series(connection, span, category=profile.category)
    return "category", canonical, history, fallback


def _methodology(
    resolved_type: TargetType,
    resolved_target: str,
    horizon: int,
    window: int,
    buffer_pct: float,
    fallback: Fallback | None,
) -> str:
    parts = [
        f"Monthly order quantity for {resolved_target} ({resolved_type}), zero-filled across "
        f"every month in the dataset.",
        f"Forecast by a trailing {window}-month moving average over a {horizon}-month horizon; "
        f"each forecast month feeds the next window.",
        f"Recommended inventory adds a {buffer_pct:g}% buffer to each forecast month.",
        "A trailing window uses only recent months, so the dataset's outsized first month — "
        "roughly 2.5x the monthly mean, an artefact of how the data was generated — does not "
        "pull the forecast the way a fitted trend line would.",
    ]
    if fallback:
        parts.insert(0, fallback.reason)
    return " ".join(parts)


def run_forecast(
    connection: psycopg.Connection,
    *,
    target_type: TargetType = "category",
    target: str,
    horizon: int = DEFAULT_HORIZON,
    buffer_pct: float = DEFAULT_BUFFER_PCT,
    window: int = DEFAULT_WINDOW,
    min_sku_months: int = MIN_SKU_MONTHS,
) -> ForecastResult:
    # Bounds are enforced here as well as in the route: ticket 6 calls this
    # function directly, so the HTTP layer is not the only entry point.
    if not 1 <= horizon <= MAX_HORIZON:
        raise ValueError(f"horizon must be between 1 and {MAX_HORIZON}, got {horizon}")
    if not 0 <= buffer_pct <= MAX_BUFFER_PCT:
        raise ValueError(f"buffer_pct must be between 0 and {MAX_BUFFER_PCT}, got {buffer_pct}")

    span = dataset_month_span(connection)
    resolved_type, resolved_target, history, fallback = _resolve(
        connection, span, target_type, target, min_sku_months
    )

    values = moving_average_forecast(
        [point.quantity for point in history], horizon=horizon, window=window
    )
    last_month = history[-1].month
    multiplier = buffer_pct / 100

    points = [
        ForecastPoint(
            month=add_months(last_month, index),
            forecast_quantity=value,
            buffer_units=value * multiplier,
            recommended_inventory=value * (1 + multiplier),
        )
        for index, value in enumerate(values, start=1)
    ]

    total_forecast = sum(point.forecast_quantity for point in points)
    total_recommended = sum(point.recommended_inventory for point in points)

    plan = [
        f"read logistics_orders, sum quantity by month where "
        f"{'product_category' if resolved_type == 'category' else 'sku'} = {resolved_target}",
        f"zero-fill every month from {history[0].month} to {last_month}",
    ]
    if fallback:
        plan.insert(
            0,
            f"{fallback.requested_target} appears in {fallback.observed_months} months, below "
            f"the {fallback.required_months} required; forecast its category instead",
        )
    plan.append(
        f"forecast {horizon} months with a trailing {window}-month moving average, each "
        f"forecast month feeding the next window"
    )
    plan.append(f"add a {buffer_pct:g}% buffer to each forecast month")

    return ForecastResult(
        requested_target=target,
        requested_target_type=target_type,
        resolved_target=resolved_target,
        resolved_target_type=resolved_type,
        horizon=horizon,
        window=window,
        method=f"{window}-month moving average",
        history=[HistoryPoint(month=p.month, quantity=p.quantity) for p in history],
        forecast=points,
        recommendation=Recommendation(
            buffer_pct=buffer_pct,
            total_forecast=total_forecast,
            total_recommended=total_recommended,
            text=(
                f"Plan about {round(total_recommended)} units of {resolved_target} across the "
                f"next {horizon} months — {round(total_forecast)} forecast plus a "
                f"{buffer_pct:g}% buffer."
            ),
        ),
        methodology=_methodology(
            resolved_type, resolved_target, horizon, window, buffer_pct, fallback
        ),
        fallback=fallback,
        explainability=ForecastExplainability(
            metric_definition=(
                "Total ordered units per calendar month, zero-filled so a month with no "
                "orders counts as zero demand rather than being skipped."
            ),
            dimension="product_category" if resolved_type == "category" else "sku",
            target=resolved_target,
            training_window=ResolvedWindow(
                start=history[0].month,
                end=last_month,
                anchor=last_month,
                label="the full available history",
            ),
            filters_applied={},
            ignored_filters=["carrier", "date range"],
            query_plan=plan,
            history_points=len(history),
            forecast_points=len(points),
        ),
    )
