# Logistics Intelligence Dashboard

AI-powered logistics analytics: dashboard KPIs, natural-language questions
answered from computed data, and category-level demand forecasting.

Full documentation lands with ticket 6. This covers running what exists today.

## Local development

Requires Python 3.12 (`.python-version`) and Node 24 (`.nvmrc`). The toolchain
floor is `^20.19.0 || >=22.12.0`, declared in `web/package.json` engines.

Vercel picks the build's Node version from Project Settings (default 24.x).
`engines.node` overrides it only from a *root* `package.json`, and this repo
deliberately has none — a root `package.json` risks Vercel detecting a Node
project and overriding the FastAPI preset.

```bash
# Backend
uv venv --python 3.12
uv pip install -r pyproject.toml --extra dev
.venv/bin/python -m uvicorn backend.app:app --port 8000 --reload

# Frontend (separate terminal)
npm --prefix web install
npm --prefix web run dev
```

The app is served at <http://localhost:5173>. Vite proxies `/api` to uvicorn on
port 8000, so frontend code uses the same relative paths it uses on Vercel.

To exercise the deployed topology instead — one FastAPI function serving both
the API and the built React bundle — build the frontend and run the app alone:

```bash
npm --prefix web run build
.venv/bin/python -m uvicorn backend.app:app --port 8000
```

To run it under Vercel's own runtime without a Vercel account:

```bash
npx vercel dev -L
```

## Tests

```bash
.venv/bin/python -m pytest        # backend
npm --prefix web run test         # frontend
npm --prefix web run build        # typecheck + production build
```

## Deployment

Vercel's FastAPI preset serves the whole app as a single function. The app is
resolved from `tool.vercel.entrypoint` in `pyproject.toml`; `app.frontend()`
publishes `web/dist` to the CDN, and API routes take priority over it. There is
no `vercel.json` rewrite — a rewrite would hand the function the *destination*
path and every API route would 404.

## Environment variables

Copy `.env.example` to `.env`. Every value is optional until the ticket that
needs it; the service boots without them.

| Variable | Used by | Notes |
| --- | --- | --- |
| `DATABASE_URL` | app runtime | Neon **pooled** endpoint (host contains `-pooler`) |
| `DATABASE_DIRECT_URL` | schema + seed scripts | Neon direct endpoint |
| `GEMINI_API_KEY` | question interpretation | Not required for the dashboard |

No secrets are committed; `.env` is gitignored.
