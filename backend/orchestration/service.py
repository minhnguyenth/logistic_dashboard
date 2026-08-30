"""The orchestration pipeline.

Interpret with Gemini, fall back deterministically only on failure, apply the
deterministic guards, inherit the dashboard's filters, execute the shipped tool,
then derive caveats and write the answer in Python.

The guards outrank the model: if a question names a concept the dataset cannot
answer, it is unsupported even when the model routed it to a metric.
"""

from __future__ import annotations

from typing import Any, Literal

import psycopg
from pydantic import BaseModel, Field

from backend.analytics.query_tool import dataset_bounds, run_query
from backend.analytics.spec import Filters, QueryResult
from backend.forecasting.tool import ForecastResult, ForecastTargetNotFound, run_forecast
from backend.orchestration import answers
from backend.orchestration.context import (
    detect_ambiguity,
    detect_unmappable_fragment,
    detect_unsupported,
)
from backend.orchestration.fallback import classify
from backend.orchestration.interpreter import (
    InterpreterError,
    InterpreterRateLimited,
    InterpreterTimeout,
    ModelClient,
    interpret,
)
from backend.orchestration.plan import (
    ClarificationRoute,
    ForecastRoute,
    InterpretedRoute,
    PlanError,
    QueryRoute,
    Route,
    UnsupportedRoute,
    to_plan,
)
from backend.orchestration.resolver import resolve_value

Source = Literal["gemini", "fallback", "guard"]

#: Why the model did not answer. Typed so the UI can say the right thing rather
#: than parse prose — and so "quota exhausted" is never shown as "no API key".
Degradation = Literal["no_api_key", "quota_exhausted", "timeout", "invalid_output"]

DEGRADATION_TEXT: dict[str, str] = {
    "no_api_key": "No Gemini API key is configured",
    "quota_exhausted": "Gemini's request quota is exhausted",
    "timeout": "Gemini took too long to respond",
    "invalid_output": "Gemini returned something this app could not use",
}

def forecast_ignores(dashboard: Filters) -> list[str]:
    """Dashboard filters a forecast deliberately drops — and only those that
    were actually set.

    Carrier has no bearing on demand, and clipping the training window to a
    dashboard date range would leave a trailing average averaging the wrong
    months. Listing them when nothing was filtered makes the trace read as if
    something was discarded, which costs it credibility.
    """
    default = Filters()
    ignored = []
    if dashboard.carrier:
        ignored.append("carrier")
    if dashboard.has_explicit_dates or dashboard.window != default.window:
        ignored.append("date range")
    return ignored


class Orchestration(BaseModel):
    route: Route
    tool: Literal["query", "forecast"] | None = None
    intent: str = ""
    source: Source
    structured_input: dict[str, Any] = Field(default_factory=dict)
    inherited_filters: dict[str, list[str]] = Field(default_factory=dict)
    overrides: list[str] = Field(default_factory=list)
    ignored: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)
    degraded: Degradation | None = None


class AskResponse(BaseModel):
    question: str
    orchestration: Orchestration
    answer: str
    caveats: list[str] = Field(default_factory=list)
    query: QueryResult | None = None
    forecast: ForecastResult | None = None


def _interpret(
    question: str,
    connection: psycopg.Connection,
    filter_values: dict[str, list[str]],
    client: ModelClient | None,
) -> tuple[InterpretedRoute | None, Source, list[str], Degradation | None]:
    bounds = dataset_bounds(connection)

    # Whether a key exists is known here, so it is never inferred from an
    # exception type. A quota error was being reported as a missing key, which
    # sends whoever reads it to fix the wrong thing.
    cause: Degradation
    if client is None:
        cause = "no_api_key"
    else:
        try:
            return interpret(
                question, bounds=bounds, filter_values=filter_values, client=client
            ), "gemini", [], None
        except InterpreterRateLimited:
            cause = "quota_exhausted"
        except InterpreterTimeout:
            cause = "timeout"
        except InterpreterError:
            cause = "invalid_output"

    envelope = classify(question, filter_values)
    reason = DEGRADATION_TEXT[cause]
    note = (
        f"{reason}; answered from the deterministic classifier."
        if envelope
        else f"{reason}, and the question is outside the deterministic fallback's scope."
    )
    return envelope, "fallback", [note], cause


def _resolve_filter_values(
    envelope: InterpretedRoute, filter_values: dict[str, list[str]]
) -> tuple[InterpretedRoute, list[str]]:
    """Map question wording onto stored values; report anything unresolvable."""
    unresolved: list[str] = []
    changes: dict[str, list[str]] = {}

    for field in ("carrier", "region", "status", "product_category", "warehouse"):
        raw_values = getattr(envelope, field)
        if not raw_values:
            continue
        allowed = filter_values.get(field, [])
        resolved: list[str] = []
        for raw in raw_values:
            match = resolve_value(raw, allowed)
            if match.value:
                resolved.append(match.value)
            else:
                unresolved.append(raw)
        changes[field] = resolved

    return envelope.model_copy(update=changes), unresolved


def _resolve_forecast_target(
    envelope: InterpretedRoute, filter_values: dict[str, list[str]]
) -> InterpretedRoute:
    """Trust the target, not the label the model put on it.

    Asked to forecast CRAYON, the model returned `target_type="sku"`. CRAYON is
    a category, and the SKU lookup would have 404'd on a question the tools can
    answer perfectly well. If the target names a known category, it is one.
    """
    if envelope.route != "forecast" or not envelope.target:
        return envelope

    match = resolve_value(envelope.target, filter_values.get("product_category", []))
    if match.value:
        return envelope.model_copy(update={"target_type": "category", "target": match.value})
    return envelope


def _inherit(spec_filters: Filters, dashboard: Filters) -> tuple[Filters, dict, list[str]]:
    """Dashboard filters apply unless the question set the same field."""
    inherited: dict[str, list[str]] = {}
    overrides: list[str] = []
    update: dict[str, Any] = {}

    for field in ("carrier", "region", "status", "product_category", "warehouse"):
        asked = getattr(spec_filters, field)
        globally = getattr(dashboard, field)
        if asked:
            if globally and asked != globally:
                overrides.append(f"{field}: {', '.join(asked)} (overrides {', '.join(globally)})")
        elif globally:
            update[field] = list(globally)
            inherited[field] = list(globally)

    if not spec_filters.has_explicit_dates and spec_filters.window == Filters().window:
        if dashboard.has_explicit_dates:
            update["date_from"] = dashboard.date_from
            update["date_to"] = dashboard.date_to
            inherited["date range"] = [str(dashboard.date_from), str(dashboard.date_to)]
        elif dashboard.window != Filters().window:
            update["window"] = dashboard.window
            inherited["period"] = [dashboard.window.value]
    elif dashboard.window != Filters().window or dashboard.has_explicit_dates:
        overrides.append("time range: taken from the question")

    return spec_filters.model_copy(update=update), inherited, overrides


def ask(
    question: str,
    connection: psycopg.Connection,
    *,
    filter_values: dict[str, list[str]],
    dashboard_filters: Filters | None = None,
    client: ModelClient | None = None,
) -> AskResponse:
    dashboard = dashboard_filters or Filters()

    # Deterministic guards run first and are not overridable by the model.
    unsupported = detect_unsupported(question)
    if unsupported:
        route = UnsupportedRoute(intent="unsupported_concept", reason=unsupported)
        return AskResponse(
            question=question,
            orchestration=Orchestration(route="unsupported", source="guard", intent=route.intent),
            answer=answers.answer_for_unsupported(route),
        )

    ambiguity = detect_ambiguity(question)
    if ambiguity:
        reason, options = ambiguity
        route = ClarificationRoute(intent="ambiguous_metric", reason=reason, options=options)
        return AskResponse(
            question=question,
            orchestration=Orchestration(
                route="clarification", source="guard", intent=route.intent
            ),
            answer=answers.answer_for_clarification(route),
        )

    envelope, source, notes, degraded = _interpret(question, connection, filter_values, client)

    if envelope is None:
        prefix = f"{DEGRADATION_TEXT[degraded]}, so " if degraded else ""
        return AskResponse(
            question=question,
            orchestration=Orchestration(
                route="unsupported", source=source, notes=notes, degraded=degraded
            ),
            answer=(
                f"{prefix}I could not interpret that question. These still work without the "
                "model: a metric by carrier, region or warehouse; a metric over time; or a "
                "demand forecast for a product category. The Dashboard, Data and Forecast "
                "tabs are unaffected."
            ),
        )

    envelope = _resolve_forecast_target(envelope, filter_values)
    envelope, unresolved = _resolve_filter_values(envelope, filter_values)
    if unresolved:
        route = ClarificationRoute(
            intent="unresolved_value",
            reason=f"I could not match {', '.join(repr(v) for v in unresolved)} to a value in the data.",
            options=[],
        )
        return AskResponse(
            question=question,
            orchestration=Orchestration(
                route="clarification", source=source, intent=route.intent,
                notes=notes, degraded=degraded,
            ),
            answer=answers.answer_for_clarification(route),
        )

    try:
        plan = to_plan(envelope)
    except PlanError as exc:
        return AskResponse(
            question=question,
            orchestration=Orchestration(
                route="unsupported", source=source, notes=notes, degraded=degraded
            ),
            answer=f"I could not turn that into a runnable question: {exc}.",
        )

    # After interpretation and on *both* paths: the run that motivated this
    # guard was answered by the deterministic classifier, not by Gemini.
    if isinstance(plan, (QueryRoute, ForecastRoute)):
        applied = {
            field: list(values)
            for field in ("carrier", "region", "status", "product_category", "warehouse")
            if (values := getattr(envelope, field))
        }
        fragment = detect_unmappable_fragment(question, applied)
        if fragment:
            route = ClarificationRoute(
                intent="unmappable_scope",
                reason=(
                    f"I could not match \u201c{fragment}\u201d to a carrier, region, warehouse, "
                    f"status, product category, or SKU in the data, so I have not answered a "
                    f"narrower question than you asked."
                ),
            )
            return AskResponse(
                question=question,
                orchestration=Orchestration(
                    route="clarification", source=source, intent=route.intent,
                    notes=notes, degraded=degraded,
                ),
                answer=answers.answer_for_clarification(route),
            )

    if isinstance(plan, QueryRoute):
        filters, inherited, overrides = _inherit(plan.query.filters, dashboard)
        spec = plan.query.model_copy(update={"filters": filters})
        result = run_query(spec, connection)
        return AskResponse(
            question=question,
            orchestration=Orchestration(
                route="query",
                tool="query",
                intent=plan.intent,
                source=source,
                structured_input=spec.model_dump(mode="json"),
                inherited_filters=inherited,
                overrides=overrides,
                notes=notes,
                degraded=degraded,
            ),
            answer=answers.answer_for_query(result),
            caveats=answers.caveats_for_query(result),
            query=result,
        )

    if isinstance(plan, ForecastRoute):
        try:
            result: ForecastResult = run_forecast(
                connection,
                target_type=plan.target_type,
                target=plan.target,
                horizon=plan.horizon,
                buffer_pct=plan.buffer_pct,
            )
        except ForecastTargetNotFound as exc:
            return AskResponse(
                question=question,
                orchestration=Orchestration(
                    route="unsupported", source=source, notes=notes, degraded=degraded
                ),
                answer=str(exc),
            )
        return AskResponse(
            question=question,
            orchestration=Orchestration(
                route="forecast",
                tool="forecast",
                intent=plan.intent,
                source=source,
                structured_input=plan.model_dump(mode="json"),
                ignored=forecast_ignores(dashboard),
                notes=notes,
                degraded=degraded,
            ),
            answer=answers.answer_for_forecast(result),
            caveats=answers.caveats_for_forecast(result),
            forecast=result,
        )

    if isinstance(plan, ClarificationRoute):
        return AskResponse(
            question=question,
            orchestration=Orchestration(
                route="clarification", intent=plan.intent, source=source,
                notes=notes, degraded=degraded,
            ),
            answer=answers.answer_for_clarification(plan),
        )

    return AskResponse(
        question=question,
        orchestration=Orchestration(
            route="unsupported", intent=plan.intent, source=source,
            notes=notes, degraded=degraded,
        ),
        answer=answers.answer_for_unsupported(plan),
    )
