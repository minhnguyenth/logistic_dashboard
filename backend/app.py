"""FastAPI application.

Deployment splits the two surfaces. `vercel.json` rewrites `/api/:path*` to the
Python function at `api/index.py`, which re-exports this app, and everything
else to `/index.html` from the static build in `web/dist`. So in production
FastAPI only ever sees `/api/*`.

`app.frontend()` below still serves the built bundle when the app runs on its
own — `uvicorn backend.app:app` gives the whole product on one port locally,
matching the deployed paths without needing the Vercel CLI.

API routes carry the `/api` prefix and take priority over the frontend mount
regardless of declaration order.
"""

from fastapi import FastAPI

from backend.analytics.routes import router as analytics_router
from backend.forecasting.routes import router as forecasting_router
from backend.orchestration.routes import router as orchestration_router

app = FastAPI(title="Logistics Intelligence API")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(analytics_router)
app.include_router(forecasting_router)
app.include_router(orchestration_router)


# Relative to the project root, matching Vercel's working directory. Declared
# as a literal so the build step can find and promote it to the CDN.
# `check_dir=False`: the backend must still import when the frontend has not
# been built yet, which is the normal state during local API work and testing.
app.frontend("/", directory="web/dist", fallback="index.html", check_dir=False)
