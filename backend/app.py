"""FastAPI application — the single Vercel Function for this project.

Vercel's FastAPI preset serves the whole app from one function and routes every
request to it, so no `vercel.json` rewrite is involved. API routes carry the
`/api` prefix and take priority over frontend files regardless of declaration
order; everything else falls through to the built React bundle.
"""

from fastapi import FastAPI

from backend.analytics.routes import router as analytics_router

app = FastAPI(title="Logistics Intelligence API")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(analytics_router)


# Relative to the project root, matching Vercel's working directory. Declared
# as a literal so the build step can find and promote it to the CDN.
# `check_dir=False`: the backend must still import when the frontend has not
# been built yet, which is the normal state during local API work and testing.
app.frontend("/", directory="web/dist", fallback="index.html", check_dir=False)
