# Logistics Intelligence Dashboard

AI-powered logistics analytics: dashboard KPIs, natural-language questions
answered from computed data, and category-level demand forecasting.

**Live app: <https://logistic-dashboard-two.vercel.app>**

No login required. The Ask AI tab falls back to a deterministic classifier when
Gemini's free-tier quota is spent — it says so on screen when that happens, and
the Dashboard, Forecast and Data tabs never use the model at all.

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

## Ask AI

`POST /api/query` — a natural-language question plus the dashboard's current
filters. Gemini chooses a route; it never writes SQL, never computes a number,
and never writes the answer sentence.

### How a question is interpreted

Gemini is given the metric list, dimensions, grains, the values each filter can
take, and column meanings — all derived from the shipped modules, not restated,
so the prompt cannot drift from the code. It returns one flat, enum-typed
envelope: `route`, plus the fields that route needs.

Because `metric`, `dimension` and `granularity` are the **shipped enums**, a
metric that does not exist fails Pydantic validation before anything runs. The
envelope forbids extra fields, so a model that tries to smuggle a `sql` key is
rejected rather than partially honoured. There is no field a query could travel
in.

The envelope is flat rather than a discriminated union, and the schema is
sanitised before it is sent. Both were settled by measurement, not by reading
the docs — `scripts/gemini_spike.py` re-runs the checks:

| Finding | Consequence |
| --- | --- |
| A Pydantic discriminated union (`oneOf` + `discriminator` + `$defs`) is **rejected** | The flat envelope is required, not a preference |
| `additionalProperties` is **rejected** with a 400 | `extra="forbid"` cannot be sent. `gemini_schema()` strips it and inlines `$ref`s; forbidding extras still holds where it matters, validating the *response*, which happens locally |
| `gemini-2.5-flash` is **no longer available to new users** | The default model chain is `gemini-3.7-flash`, `gemini-3.6-flash`, `gemini-3.5-flash`, then `gemini-3.5-flash-lite` |
| Latency is highly variable — most calls 2-4s, but individual calls hit 22s, 29s and 43s | The timeout is 45s, set for the tail. At the 6s I first guessed, a slow call would silently fall back |
| Thinking roughly doubles latency for no better route | `thinking_level="low"` — routing is classification, not reasoning |

Two model mistakes are corrected deterministically rather than trusted. It set
`limit=1` on "which carrier has the highest delay rate", which would have hidden
every group the guardrail compares — so `limit` is not a field the model can
set. And it labelled `CRAYON` as a SKU, which would have 404'd an answerable
question — so a target naming a known category is treated as one.

### How a tool is selected

| Route | What runs |
| --- | --- |
| `query` | Query Tool, with the same `QuerySpec` the dashboard uses |
| `forecast` | Forecasting Tool, the same call the Forecast tab makes |
| `clarification` | Nothing — the question does not pin down a metric |
| `unsupported` | Nothing — the dataset cannot answer it |

Two deterministic guards run **before** interpretation and outrank the model. A
question naming SLA, profit, inventory levels or discounted revenue is
unsupported no matter how the model routes it. A question like "best carrier"
asks which measure was meant instead of picking one.

### Filter inheritance

Query questions inherit the dashboard's period, region and carrier; anything the
question states overrides the inherited value, and the response reports both.
Forecasts ignore carrier and the dashboard's date range — demand is not
carrier-specific, and clipping the training window would leave a trailing
average averaging the wrong months.

### Answers are written in Python

The model picks the route; templates in `backend/orchestration/answers.py` write
the sentence from tool output. If the model wrote the prose, the one place a
number could be invented would be the sentence the user actually reads.

Caveats are derived, never authored: low-confidence groups from
`ResultRow.low_confidence`, truncation from `Explainability.truncated`, sparse
buckets from the series itself, SKU fallback from `ForecastResult.fallback`.

### When Gemini is unavailable

A deterministic classifier covers the assignment's named questions. It runs
**only** after the model fails, times out, returns unparseable output, or has no
key — never before. Those questions are exactly what a reviewer types, so
answering them by pattern-matching would mean the orchestration layer under
review never actually ran. Anything outside its vocabulary returns an honest
"could not interpret" rather than a guess.

The response says *why* it fell back — a missing key, an exhausted quota, a
timeout, or invalid output are four different problems and reporting the wrong
one sends whoever reads it to fix the wrong thing.

Gemini's free tier has request quotas per model. Ask AI tries
`gemini-3.7-flash`, then `gemini-3.6-flash`, then `gemini-3.5-flash`, then
`gemini-3.5-flash-lite` when a model reports quota exhaustion. When all
configured Gemini models are exhausted, supported questions keep working from
the deterministic classifier and report "Gemini quota is exhausted".

The dashboard, Data tab and Forecast tab do not use Gemini at all and are
unaffected by it being down.

### Prompt injection

User text is untrusted, and so is model output until it validates. Injected
instructions cannot produce SQL, reach a column that does not exist, or change a
metric definition — the worst case is a valid query for something the user did
not ask. SQL identifiers come only from enums, values are always bound
parameters, and every number and sentence comes from deterministic code.

### Request bounds

Questions are capped at 500 characters, model output at 512 tokens, and the call
times out at 45 seconds. Most calls return in 2-4s, but individual ones have
taken 22s, 29s and 43s, and a timeout near the median would turn every slow call
into a silent fallback. There is **no** application-level per-IP rate limit: a
reliable one needs shared state across serverless instances, which this project
deliberately does not add. An in-memory limiter would look like protection
without being any, so rate limiting belongs at the hosting layer.

## Assumptions and limitations

**Definitions the data forced.** There is no SLA or promised-delivery column, so
"delayed" is read from `status` and never computed. "On-time rate" is really
"not-labelled-late rate". Average delivery time covers every order that arrived
(370, exceptions included) while the on-time rate covers 359 — deliberately
different populations, which is why every metric publishes its own sample size.

**No SKU-level forecast is possible.** 355 SKUs across 400 orders; the busiest
appears in 3 months against a 6-month threshold. Every SKU request falls back to
its category and says so.

**Weekly and daily series are sparse.** 55 delayed orders across a year means a
weekly chart is mostly zeros and ones. The answer says so rather than letting
the chart imply a trend.

**Small carriers cannot be ranked.** GLS has 7 completed orders. It appears in
every chart, hatched and labelled, but never leads an answer.

**Not built:** authentication (`client_id` is a filter dimension, not a tenancy
boundary), caching (meaningless at 400 rows), query history, region-scoped
forecasting (11 of 40 region-category pairs have fewer than 6 months of
history), and any second forecasting model.

**Unsupported questions** return a reason: SLA breaches, promised dates, profit
or margin, inventory levels, stockouts, warehouse capacity, shipping cost,
customer names, and discounted revenue — order value is gross on every row,
promotional ones included.

## Future improvements

- Run `scripts/gemini_spike.py` and set the timeout from measured latency rather
  than a round number.
- Visual regression tests. Three UI defects this project shipped were caught by
  rendering, not by reading.
- Hosting-layer rate limiting on `/api/query`.
- Query history, so a reviewer can replay what they asked.
- Widen the deterministic classifier's vocabulary, measured against the model's
  routing rather than guessed at.

## AI assistance

This project was built with Claude (Anthropic) as a pair programmer: design
review, implementation, and tests. Every metric definition, guardrail threshold
and forecasting choice was checked against the dataset — the numbers in this
README and in the test suite were measured from the source CSV, not asserted.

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
| `GEMINI_MODELS` | question interpretation | Optional comma-separated model fallback chain; defaults to `gemini-3.7-flash,gemini-3.6-flash,gemini-3.5-flash,gemini-3.5-flash-lite` |
| `GEMINI_MODEL` | question interpretation | Legacy single-model setting; appended as an extra candidate unless `GEMINI_MODELS` is set |
| `TEST_DATABASE_URL` | database tests | Optional; falls back to `DATABASE_DIRECT_URL` |

No secrets are committed; `.env` is gitignored.
