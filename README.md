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

## Database

PostgreSQL is hosted on Neon. Use the pooled URL for runtime traffic and the
direct URL for schema/seed work.

```bash
cp .env.example .env                      # fill in Neon values
python scripts/seed_db.py                 # applies db/schema.sql, upserts 400 orders
```

The seed reads `.env` directly, so no `export` is needed — which also avoids
the shell splitting a Neon URL on the `&` in `&channel_binding=require`.
Environment variables set in the shell still take precedence over the file.

Re-running the seed is safe — rows upsert on `order_id`.

Manual verification against Neon:

```bash
psql "$DATABASE_DIRECT_URL" -c \
  "SELECT count(*) AS orders,
          count(*) FILTER (WHERE is_performance_completed) AS completed,
          round(avg(delivery_days) FILTER (WHERE is_performance_completed), 2) AS avg_days
   FROM logistics_orders_enriched"
-- expected: 400 | 359 | 3.69
```

### Derived fields live in one place

`db/schema.sql` defines the `logistics_orders_enriched` view. Every derived
field is declared there and nowhere else, so the dashboard endpoints and the AI
query tool cannot disagree about what "late" means:

| Field | Definition |
| --- | --- |
| `is_late` | `status = 'delayed'` — the dataset labels delays; there is no SLA column to compute against |
| `is_performance_completed` | `status IN ('delivered','delayed')` — the population for on-time rate and average delivery time |
| `delivery_days` | `delivery_date - order_date`, whenever a delivery happened |

`exception`, `in_transit` and `canceled` are excluded from the performance
population but stay visible in the dashboard's reconciliation row, so the 400
total still adds up. Averaging `delivery_days` *without* filtering on
`is_performance_completed` yields 3.83 days instead of 3.69 — a test asserts
both numbers so the distinction cannot quietly collapse.

### Read-only enforcement

`runtime_connection()` marks each transaction read-only, so a stray write fails
at the server rather than relying on convention.

It is set *per transaction*, not through connection startup options. Neon's
pooled endpoint is PgBouncer in transaction mode and rejects startup parameters
outright — `options=-c default_transaction_read_only=on` returns "unsupported
startup parameter in options". A direct PostgreSQL accepts it happily, so that
mistake passes every local test and fails only once deployed.
`test_read_only_enforcement_survives_the_pooled_endpoint` runs against the
pooled URL specifically to catch it.

## Tests

```bash
.venv/bin/python -m pytest        # backend
npm --prefix web run test         # frontend
npm --prefix web run build        # typecheck + production build
```

Database tests run against `TEST_DATABASE_URL`, falling back to
`DATABASE_DIRECT_URL` from `.env`. With neither set they skip rather than fail,
so the suite still runs on a fresh clone:

```bash
TEST_DATABASE_URL=postgresql://... .venv/bin/python -m pytest
```

They connect to a remote database, so expect tens of seconds rather than
milliseconds. `test_read_only_enforcement_survives_the_pooled_endpoint`
additionally needs `DATABASE_URL` (the pooled endpoint) and skips without it.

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
| `TEST_DATABASE_URL` | database tests | Optional; falls back to `DATABASE_DIRECT_URL` |

No secrets are committed; `.env` is gitignored.
