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
          count(*) FILTER (WHERE delivery_days IS NOT NULL) AS delivered_at_all,
          round(avg(delivery_days), 2) AS avg_days
   FROM logistics_orders_enriched"
-- expected: 400 | 359 | 370 | 3.83
```

### Derived fields live in one place

`db/schema.sql` defines the `logistics_orders_enriched` view. Every derived
field is declared there and nowhere else, so the dashboard endpoints and the AI
query tool cannot disagree about what "late" means:

| Field | Definition |
| --- | --- |
| `is_late` | `status = 'delayed'` — the dataset labels delays; there is no SLA column to compute against |
| `is_performance_completed` | `status IN ('delivered','delayed')` — the population for on-time and delay-rate metrics |
| `delivery_days` | `delivery_date - order_date`, whenever a delivery happened |

`exception`, `in_transit` and `canceled` are excluded from the performance
population but stay visible in the dashboard's reconciliation row, so the 400
total still adds up.

Two populations are in play, deliberately:

| Metric | Population | Value |
| --- | --- | --- |
| On-time rate | `is_performance_completed` — delivered + delayed | 359 orders, 84.68% |
| Average delivery time | every order that arrived, `exception` included | 370 orders, 3.83 days |

They differ, so every metric publishes its own denominator and sample size and
the KPI cards show them. A test asserts both numbers straight from the view, so
the distinction cannot quietly collapse into one.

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

## Analytics

`GET /api/meta` — dataset anchor, metric definitions, filter values, guardrail
threshold. The UI reads the anchor from here rather than hardcoding it.

`GET /api/dashboard` — KPIs and chart datasets. Accepts `window`, `date_from`,
`date_to`, `region`, `carrier`. Deliberately **not** `status`: status is the
measure the delivery KPIs are built from, so filtering by it would zero the
delayed count and flatten the delay-rate chart.

### One computation path

`backend/analytics/metrics.py` holds every metric expression. The dashboard is a
list of fixed `QuerySpec`s executed by the same `run_query` the AI layer will
call in ticket 6, so a KPI card and a chat answer to the same question cannot
disagree. Two tests enforce this: one compares dashboard output against direct
Query Tool calls, the other asserts no metric expression appears in the route or
dashboard modules at all.

### Safe query construction

A `QuerySpec` is Pydantic with enum-only metric, dimension and grain. The
compiler maps enums to fixed identifiers and binds every value as a parameter,
so nothing a caller supplies — including a language model — reaches SQL as text.
A test compiles a filter value of `'; DROP TABLE logistics_orders; --` and
asserts it appears in the parameters and never in the statement.

### Sample-size guardrail

Rate metrics carry the completed-order count behind each value. Groups below
**20** completed orders are returned and flagged `low_confidence`, but excluded
from `headline`. This matters for a question the spec names explicitly: GLS has
the highest raw delay rate in this dataset on **7** completed orders, while the
volume-qualified answer is USPS at 46. Both are reported; only the second leads.

`GET /api/orders` — paginated raw rows for the Data tab, max page size 100,
with local `status` / `product_category` / `warehouse` filters.

### Frontend

Four tabs over one dataset. The dashboard reads its filters from the URL, so a
filtered view can be shared or reloaded exactly as it was.

- **Explainability is one component**, reused behind every KPI and every chart:
  metric definition, resolved window and anchor, grouping, filters, denominator,
  guardrail threshold, query plan, and whether rows were truncated.
- **KPI cards print their denominator.** Average delivery time covers 370
  orders and the on-time rate 359 — different populations by design, so both
  sample sizes are on screen rather than left to be inferred.
- **A status reconciliation row** shows all five statuses and the total, because
  delivered + delayed does not equal 400 and a reviewer doing that arithmetic
  deserves to see where the remainder went.
- **Low-confidence groups are hatched, labelled with their sample size, and
  named in prose** under the carrier chart: GLS ranks highest on 7 completed
  orders; USPS leads among carriers with enough volume.

### Charts

Plotly is **dynamically imported**:

| chunk | gzipped |
| --- | --- |
| app entry | 66.1 kB |
| CSS | 2.4 kB |
| Plotly (lazy) | 379.5 kB |

Be honest about what that buys. Dashboard is the default tab, so the landing
view still pulls ~445 kB gzipped — well past a 300 kB budget. Lazy loading buys
**sequencing, not size**: the shell, filters and KPI numbers paint from the
66 kB entry chunk while Plotly streams in behind them, and the Data tab never
loads it at all. There is no smaller Plotly build that covers line, bar and pie,
so this is the floor for charting with Plotly rather than an optimisation still
to be made.

Chart type is chosen by the backend from the shape of the question (`value`,
`line`, `bar`, `pie`); the frontend owns rendering and all styling, which lives
in one wrapper so no caller sets its own colours.

Status colours are a fixed status palette, not a series palette, and were
checked with a colour-vision validator in the order the donut draws them: the
worst adjacent pair is ΔE 10.3 under protanopia and 18.7 with normal vision.
Amber and salmon sit below 3:1 on white by design — every chart using them
carries direct labels, so colour never carries meaning alone.

`GET /api/forecast` — demand forecast and inventory recommendation. Parameters:
`target`, `target_type` (`category` | `sku`), `horizon` (1–12, default 4),
`buffer_pct` (default 15).

### Forecasting

Monthly order quantity, zero-filled — a month with no orders is real
information, and dropping it would make a trailing average silently average the
wrong months. Forecast by a **trailing 3-month moving average**, each forecast
month feeding the next window.

A moving average rather than a fitted trend: twelve monthly points per category
is too few for a trend line to report anything but noise, and the dataset's
outsized first month would drag a regression toward zero.

**Every SKU request falls back to its category, and says so.** The threshold is
6 months with orders; across 355 SKUs in 400 rows the busiest appears in 3. The
response carries the requested target, what it resolved to, how many months were
observed, and the reason in prose.

`recommended_inventory = forecast_quantity × (1 + buffer_pct/100)`.

Target names match case-insensitively and resolve to the canonical spelling,
since ticket 6's model will repeat whatever the user typed.

The tool never touches the language model, so forecasting keeps working when
Gemini is unreachable.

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

`vercel.json` routes the two surfaces separately:

| source | destination |
| --- | --- |
| `/api/:path*` | `api/index.py`, which re-exports `backend.app:app` |
| `/(.*)` | `/index.html` from `outputDirectory: web/dist` |

So in production FastAPI only ever receives `/api/*`, and the React build is
served as static files. API routes already carry the `/api` prefix, so the
frontend calls the same relative paths locally and in production.

Locally the same app serves both: `app.frontend()` mounts `web/dist` at `/`, so
`uvicorn backend.app:app` gives the whole product on one port with production's
paths, without needing the Vercel CLI.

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
