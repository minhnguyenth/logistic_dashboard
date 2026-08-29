"""Typed request and response models for the Query Tool.

A `QuerySpec` is the only thing the compiler accepts. Every field is an enum or
a bounded scalar, so an unrecognised metric, dimension or grain is rejected at
the boundary rather than reaching SQL. This is also what the AI layer produces
in ticket 6: the model fills in a spec, it never writes a query.
"""

from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from backend.analytics.dimensions import Dimension, Granularity
from backend.analytics.metrics import Metric, Unit
from backend.analytics.timewindow import RelativeWindow

#: Groups smaller than this are reported but excluded from headline rankings.
#: With 400 orders spread over nine carriers, the smallest has 7 completed
#: orders — enough to top a delay-rate chart on noise alone.
MIN_SAMPLE_SIZE = 20

MAX_ROWS = 500
DEFAULT_ROWS = 50


class Filters(BaseModel):
    model_config = ConfigDict(extra="forbid")

    window: RelativeWindow = RelativeWindow.ALL_TIME
    date_from: date | None = None
    date_to: date | None = None
    carrier: list[str] = Field(default_factory=list)
    region: list[str] = Field(default_factory=list)
    status: list[str] = Field(default_factory=list)
    product_category: list[str] = Field(default_factory=list)
    warehouse: list[str] = Field(default_factory=list)

    @property
    def has_explicit_dates(self) -> bool:
        return self.date_from is not None or self.date_to is not None

    @model_validator(mode="after")
    def _dates_must_not_be_inverted(self) -> "Filters":
        if self.date_from and self.date_to and self.date_from > self.date_to:
            raise ValueError("date_from must not be after date_to")
        return self


class QuerySpec(BaseModel):
    model_config = ConfigDict(extra="forbid")

    metric: Metric
    dimension: Dimension | None = None
    granularity: Granularity | None = None
    filters: Filters = Field(default_factory=Filters)
    sort: Literal["value_desc", "value_asc", "label_asc"] = "value_desc"
    limit: int = Field(default=DEFAULT_ROWS, ge=1, le=MAX_ROWS)

    @property
    def is_grouped(self) -> bool:
        return self.dimension is not None or self.granularity is not None


class ChartConfig(BaseModel):
    """What to draw, not how. The frontend owns Plotly and all styling."""

    chart_type: Literal["value", "bar", "line", "pie"]
    x: str | None = None
    y: str
    series: str | None = None


class ResolvedWindow(BaseModel):
    start: date
    end: date
    anchor: date
    label: str


class Explainability(BaseModel):
    metric: Metric
    metric_label: str
    metric_definition: str
    unit: Unit
    dimension: Dimension | None
    granularity: Granularity | None
    denominator: str | None
    sample_threshold: int | None
    resolved_window: ResolvedWindow
    filters_applied: dict[str, list[str]]
    query_plan: list[str]
    row_limit: int
    total_rows: int
    #: True when the row limit was reached, so more groups exist than are shown.
    truncated: bool = False


class ResultRow(BaseModel):
    label: str
    bucket: date | None = None
    value: float | None = None
    sample_size: int | None = None
    low_confidence: bool = False


class QueryResult(BaseModel):
    spec: QuerySpec
    rows: list[ResultRow]
    chart: ChartConfig
    explainability: Explainability
    #: Top row after low-confidence groups are removed. `None` when nothing
    #: qualifies — which is itself the honest answer for a ranking question.
    headline: ResultRow | None = None
