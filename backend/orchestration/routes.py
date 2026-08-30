"""HTTP surface for Ask AI.

POST rather than GET: the payload is free text plus the dashboard's filter
state, and a question does not belong in a URL that gets logged and cached.
"""

from __future__ import annotations

from datetime import date
from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field, ValidationError

from backend.analytics.query_tool import distinct_filter_values
from backend.analytics.routes import get_connection
from backend.analytics.spec import Filters
from backend.analytics.timewindow import RelativeWindow
from backend.config import Settings
from backend.orchestration.interpreter import MAX_QUESTION_CHARS, build_client
from backend.orchestration.service import AskResponse, ask

router = APIRouter(prefix="/api", tags=["orchestration"])

Connection = Annotated[psycopg.Connection, Depends(get_connection)]


class AskRequest(BaseModel):
    question: str = Field(min_length=1, max_length=MAX_QUESTION_CHARS)
    #: The dashboard's current filters, inherited unless the question overrides
    #: them. `status` is absent for the same reason it is not a global filter.
    window: RelativeWindow = RelativeWindow.ALL_TIME
    date_from: date | None = None
    date_to: date | None = None
    region: list[str] = Field(default_factory=list)
    carrier: list[str] = Field(default_factory=list)

    def to_filters(self) -> Filters:
        return Filters(
            window=self.window,
            date_from=self.date_from,
            date_to=self.date_to,
            region=self.region,
            carrier=self.carrier,
        )


@router.post("/query", response_model=AskResponse)
def query(request: AskRequest, connection: Connection) -> AskResponse:
    """Answer a natural-language question through the shipped tools.

    Gemini chooses a route; it never computes a number and never writes the
    answer. If it is unavailable the deterministic classifier covers the
    supported shapes, and anything else returns an honest "cannot interpret".
    """
    settings = Settings.from_env()
    try:
        dashboard = request.to_filters()
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    return ask(
        request.question,
        connection,
        filter_values=distinct_filter_values(connection),
        dashboard_filters=dashboard,
        client=build_client(settings.gemini_api_key, settings.gemini_models),
    )
