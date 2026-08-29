"""HTTP surface for forecasting.

Thin: parameter validation and error translation only. The forecast itself is
computed by the tool, which ticket 6's AI layer calls directly.
"""

from __future__ import annotations

from typing import Annotated

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Query

from backend.analytics.routes import get_connection
from backend.forecasting import tool as forecasting

router = APIRouter(prefix="/api", tags=["forecasting"])

Connection = Annotated[psycopg.Connection, Depends(get_connection)]


@router.get("/forecast", response_model=forecasting.ForecastResult)
def forecast(
    connection: Connection,
    target: str,
    target_type: forecasting.TargetType = "category",
    horizon: int = Query(default=forecasting.DEFAULT_HORIZON, ge=1, le=forecasting.MAX_HORIZON),
    buffer_pct: float = Query(default=forecasting.DEFAULT_BUFFER_PCT, ge=0, le=100),
) -> forecasting.ForecastResult:
    """Demand forecast with an inventory recommendation.

    A SKU with too little history is not an error: it resolves to the SKU's
    product category and says so, rather than returning a confident number
    built from one or two orders.
    """
    try:
        return forecasting.run_forecast(
            connection,
            target_type=target_type,
            target=target,
            horizon=horizon,
            buffer_pct=buffer_pct,
        )
    except forecasting.ForecastTargetNotFound as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
