"""The contract between the model and the tools.

Two shapes, deliberately:

`InterpretedRoute` is what Gemini fills in — flat, `extra="forbid"`, and typed
with the *shipped* enums, so an invented metric or dimension is rejected while
parsing rather than by a later hand-written check. It is flat because Gemini's
schema documentation demonstrates `anyOf`, `enum` and `$ref` but never confirms
`oneOf`, `discriminator` or external `$defs`, which a Pydantic discriminated
union emits. The enums are what make the model incapable of naming something
that does not exist; the union shape is only ergonomics, so it is applied after
parsing instead of being asked of the API.

`OrchestrationPlan` is that union, built by `to_plan()` and routed on
internally.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.analytics.dimensions import Dimension, Granularity
from backend.analytics.metrics import Metric
from backend.analytics.spec import DEFAULT_ROWS, Filters, QuerySpec
from backend.analytics.timewindow import RelativeWindow
from backend.forecasting.tool import (
    DEFAULT_BUFFER_PCT,
    DEFAULT_HORIZON,
    MAX_BUFFER_PCT,
    MAX_HORIZON,
    TargetType,
)

Route = Literal["query", "forecast", "clarification", "unsupported"]
Sort = Literal["value_desc", "value_asc", "label_asc"]


class PlanError(ValueError):
    """A structurally valid envelope that does not describe a runnable route."""


#: Clarification and unsupported routes are the only places model-authored prose
#: reaches the user, and they are exactly the routes where nothing was computed.
#: A figure in that text is therefore always fabricated, so any digit disqualifies
#: the sentence and a deterministic one is used instead.
_HAS_DIGIT = re.compile(r"\d")

SAFE_REASON = {
    "clarification": (
        "That question does not say which measure to use, so answering it would mean "
        "choosing one on your behalf."
    ),
    "unsupported": "That question cannot be answered from this dataset.",
}


def without_fabricated_figures(text: str, route: str) -> str:
    """Replace model prose that states a figure, since none was computed."""
    return SAFE_REASON[route] if _HAS_DIGIT.search(text) else text


class InterpretedRoute(BaseModel):
    """The flat envelope Gemini returns. Every field is enum-typed or scalar."""

    model_config = ConfigDict(extra="forbid")

    route: Route
    intent: str = ""

    # Query fields
    metric: Metric | None = None
    dimension: Dimension | None = None
    granularity: Granularity | None = None
    sort: Sort | None = None
    # `limit` is deliberately absent. Asked for one, the model returned limit=1
    # on "which carrier has the highest delay rate", which would have returned a
    # single row and hidden the comparison the sample-size guardrail depends on.
    # The Query Tool's default is correct for every supported question.

    # Filters
    window: RelativeWindow | None = None
    date_from: date | None = None
    date_to: date | None = None
    carrier: list[str] = Field(default_factory=list)
    region: list[str] = Field(default_factory=list)
    status: list[str] = Field(default_factory=list)
    product_category: list[str] = Field(default_factory=list)
    warehouse: list[str] = Field(default_factory=list)

    # Forecast fields
    target_type: TargetType | None = None
    target: str | None = None
    horizon: int | None = Field(default=None, ge=1, le=MAX_HORIZON)
    buffer_pct: float | None = Field(default=None, ge=0, le=MAX_BUFFER_PCT)

    # Outcome fields
    reason: str | None = None
    options: list[str] = Field(default_factory=list)

    def to_filters(self) -> Filters:
        return Filters(
            window=self.window or RelativeWindow.ALL_TIME,
            date_from=self.date_from,
            date_to=self.date_to,
            carrier=self.carrier,
            region=self.region,
            status=self.status,
            product_category=self.product_category,
            warehouse=self.warehouse,
        )


class QueryRoute(BaseModel):
    route: Literal["query"] = "query"
    intent: str = ""
    query: QuerySpec


class ForecastRoute(BaseModel):
    route: Literal["forecast"] = "forecast"
    intent: str = ""
    target_type: TargetType = "category"
    target: str
    horizon: int = Field(default=DEFAULT_HORIZON, ge=1, le=MAX_HORIZON)
    buffer_pct: float = Field(default=DEFAULT_BUFFER_PCT, ge=0, le=MAX_BUFFER_PCT)


class ClarificationRoute(BaseModel):
    route: Literal["clarification"] = "clarification"
    intent: str = ""
    reason: str
    options: list[str] = Field(default_factory=list)


class UnsupportedRoute(BaseModel):
    route: Literal["unsupported"] = "unsupported"
    intent: str = ""
    reason: str


OrchestrationPlan = Annotated[
    QueryRoute | ForecastRoute | ClarificationRoute | UnsupportedRoute,
    Field(discriminator="route"),
]


def to_plan(envelope: InterpretedRoute) -> QueryRoute | ForecastRoute | ClarificationRoute | UnsupportedRoute:
    """Turn a parsed envelope into a runnable route, or refuse."""
    if envelope.route == "query":
        if envelope.metric is None:
            raise PlanError("a query route needs a metric")
        return QueryRoute(
            intent=envelope.intent,
            query=QuerySpec(
                metric=envelope.metric,
                dimension=envelope.dimension,
                granularity=envelope.granularity,
                filters=envelope.to_filters(),
                sort=envelope.sort or "value_desc",
                limit=DEFAULT_ROWS,
            ),
        )

    if envelope.route == "forecast":
        if not envelope.target:
            raise PlanError("a forecast route needs a target")
        return ForecastRoute(
            intent=envelope.intent,
            target_type=envelope.target_type or "category",
            target=envelope.target,
            horizon=envelope.horizon or DEFAULT_HORIZON,
            buffer_pct=(
                DEFAULT_BUFFER_PCT if envelope.buffer_pct is None else envelope.buffer_pct
            ),
        )

    if not envelope.reason:
        raise PlanError(f"a {envelope.route} route needs a reason")

    if envelope.route == "clarification":
        return ClarificationRoute(
            intent=envelope.intent,
            reason=without_fabricated_figures(envelope.reason, "clarification"),
            # An option naming a figure is a claim about data nobody queried.
            options=[o for o in envelope.options if not _HAS_DIGIT.search(o)],
        )
    return UnsupportedRoute(
        intent=envelope.intent,
        reason=without_fabricated_figures(envelope.reason, "unsupported"),
    )
