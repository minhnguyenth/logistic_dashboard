import { vi } from 'vitest'

import type {
  AskResponse,
  DashboardResponse,
  ForecastResult,
  MetaResponse,
  OrdersPage,
  QueryResult,
} from '../api/types'

export const META: MetaResponse = {
  dataset: {
    first_order_date: '2025-01-01',
    last_order_date: '2025-12-30',
    anchor: '2025-12-30',
    note: 'Relative dates resolve against the dataset anchor, not the current date.',
  },
  metrics: [
    {
      key: 'on_time_rate',
      label: 'On-time delivery rate',
      unit: 'rate',
      definition: 'Delivered ÷ (delivered + delayed).',
      denominator: 'count(*) FILTER (WHERE is_performance_completed)',
    },
  ],
  dimensions: { carrier: 'Carrier' },
  granularities: ['month'],
  relative_windows: ['all_time', 'last_month'],
  filter_values: {
    region: ['EU', 'UK'],
    carrier: ['DHL', 'USPS'],
    status: ['delivered', 'delayed'],
    product_category: ['CRAYON'],
    warehouse: ['LON-FC1'],
  },
  min_sample_size: 20,
}

function result(overrides: Partial<QueryResult> = {}): QueryResult {
  return {
    rows: [{ label: 'All orders', bucket: null, value: 400, sample_size: null, low_confidence: false }],
    chart: { chart_type: 'value', x: null, y: 'total_orders', series: null },
    headline: null,
    explainability: {
      metric: 'total_orders',
      metric_label: 'Total orders',
      metric_definition: 'Count of orders placed, all statuses included.',
      unit: 'count',
      dimension: null,
      granularity: null,
      denominator: null,
      sample_threshold: null,
      resolved_window: {
        start: '2025-01-01',
        end: '2025-12-30',
        anchor: '2025-12-30',
        label: 'the full dataset',
      },
      filters_applied: {},
      query_plan: ['read logistics_orders_enriched'],
      row_limit: 50,
      total_rows: 1,
      truncated: false,
    },
    ...overrides,
  }
}

export const DASHBOARD: DashboardResponse = {
  window: { start: '2025-01-01', end: '2025-12-30', anchor: '2025-12-30', label: 'the full dataset' },
  kpis: [
    { key: 'total_orders', title: 'Total orders', result: result() },
    {
      key: 'on_time_rate',
      title: 'On-time rate',
      result: result({
        rows: [{ label: 'All orders', bucket: null, value: 0.8468, sample_size: 359, low_confidence: false }],
        explainability: {
          ...result().explainability,
          metric: 'on_time_rate',
          metric_label: 'On-time delivery rate',
          metric_definition: 'Delivered ÷ (delivered + delayed).',
          unit: 'rate',
          denominator: 'count(*) FILTER (WHERE is_performance_completed)',
          sample_threshold: 20,
          filters_applied: { region: ['UK'] },
        },
      }),
    },
  ],
  charts: [
    {
      key: 'status_breakdown',
      title: 'Delivery performance',
      result: result({
        rows: [
          { label: 'delivered', bucket: null, value: 304, sample_size: null, low_confidence: false },
          { label: 'delayed', bucket: null, value: 55, sample_size: null, low_confidence: false },
          { label: 'in_transit', bucket: null, value: 27, sample_size: null, low_confidence: false },
          { label: 'exception', bucket: null, value: 11, sample_size: null, low_confidence: false },
          { label: 'canceled', bucket: null, value: 3, sample_size: null, low_confidence: false },
        ],
        chart: { chart_type: 'pie', x: 'label', y: 'order_volume', series: null },
      }),
    },
    {
      key: 'delay_rate_by_carrier',
      title: 'Delay rate by carrier',
      result: result({
        rows: [
          { label: 'GLS', bucket: null, value: 0.286, sample_size: 7, low_confidence: true },
          { label: 'USPS', bucket: null, value: 0.239, sample_size: 46, low_confidence: false },
        ],
        chart: { chart_type: 'bar', x: 'label', y: 'delay_rate', series: null },
        headline: { label: 'USPS', bucket: null, value: 0.239, sample_size: 46, low_confidence: false },
      }),
    },
  ],
}

export const ORDERS: OrdersPage = {
  rows: [
    { order_id: 'ORD-0001', order_date: '2025-12-30', status: 'delivered', carrier: 'DHL', is_late: false, delivery_days: 3 },
    { order_id: 'ORD-0002', order_date: '2025-12-29', status: 'delayed', carrier: 'USPS', is_late: true, delivery_days: 7 },
  ],
  pagination: { page: 1, page_size: 25, total_rows: 400, total_pages: 16 },
}

export const FORECAST: ForecastResult = {
  requested_target: 'CRAYON',
  requested_target_type: 'category',
  resolved_target: 'CRAYON',
  resolved_target_type: 'category',
  horizon: 4,
  window: 3,
  method: '3-month moving average',
  history: [
    { month: '2025-10-01', quantity: 14 },
    { month: '2025-11-01', quantity: 4 },
    { month: '2025-12-01', quantity: 16 },
  ],
  forecast: [
    { month: '2026-01-01', forecast_quantity: 11.33, buffer_units: 1.7, recommended_inventory: 13.03 },
    { month: '2026-02-01', forecast_quantity: 10.44, buffer_units: 1.57, recommended_inventory: 12.01 },
  ],
  recommendation: {
    buffer_pct: 15,
    total_forecast: 21.77,
    total_recommended: 25.04,
    text: 'Plan about 25 units of CRAYON across the next 4 months — 22 forecast plus a 15% buffer.',
  },
  methodology:
    'Monthly order quantity for CRAYON (category), zero-filled. Forecast by a trailing 3-month moving average.',
  fallback: null,
  chart: { chart_type: 'line', x: 'month', y: 'quantity', series: 'observed_vs_forecast' },
  explainability: {
    metric: 'monthly_quantity',
    metric_label: 'Monthly order quantity',
    metric_definition: 'Total ordered units per calendar month, zero-filled.',
    dimension: 'product_category',
    target: 'CRAYON',
    training_window: {
      start: '2025-01-01', end: '2025-12-01', anchor: '2025-12-01',
      label: 'the full available history',
    },
    filters_applied: {},
    ignored_filters: ['carrier', 'date range'],
    query_plan: ['read logistics_orders, sum quantity by month where product_category = CRAYON'],
    history_points: 12,
    forecast_points: 4,
  },
}

export const SKU_FALLBACK_FORECAST: ForecastResult = {
  ...FORECAST,
  requested_target: 'CRAYON-0008',
  requested_target_type: 'sku',
  fallback: {
    requested_target: 'CRAYON-0008',
    observed_months: 2,
    required_months: 6,
    reason:
      "CRAYON-0008 has orders in 2 of the dataset's months, below the 6 needed for a SKU-level forecast. Forecasting its product category, CRAYON, instead.",
  },
}

export const ASK_QUERY: AskResponse = {
  question: 'Which carrier has the highest delay rate?',
  orchestration: {
    route: 'query',
    degraded: null,
    tool: 'query',
    intent: 'delay_rate_lookup',
    source: 'gemini',
    structured_input: { metric: 'delay_rate', dimension: 'carrier' },
    inherited_filters: { region: ['UK'] },
    overrides: [],
    ignored: [],
    notes: [],
  },
  answer:
    'USPS has the highest delay rate among groups with at least 20 completed orders: 23.9% (46 completed orders). GLS is highest overall at 28.6%, but on only 7 completed orders, so it is marked low confidence.',
  caveats: ['1 group(s) have fewer than 20 completed orders (GLS); they are shown but excluded from the headline answer.'],
  query: DASHBOARD.charts[1].result,
  forecast: null,
}

export const ASK_FORECAST: AskResponse = {
  question: 'Predict demand for CRAYON for the next 4 months',
  orchestration: {
    route: 'forecast',
    degraded: 'quota_exhausted',
    tool: 'forecast',
    intent: 'demand_forecast',
    source: 'fallback',
    structured_input: { target: 'CRAYON', horizon: 4 },
    inherited_filters: {},
    overrides: [],
    ignored: ['carrier', 'date range'],
    notes: ["Gemini's request quota is exhausted; answered from the deterministic classifier."],
  },
  answer: 'Plan about 25 units of CRAYON across the next 4 months.',
  caveats: ['Forecast by a trailing 3-month moving average over 4 months.'],
  query: null,
  forecast: FORECAST,
}

export const ASK_UNSUPPORTED: AskResponse = {
  question: 'Which carrier violated SLA?',
  orchestration: {
    route: 'unsupported',
    degraded: null,
    tool: null,
    intent: 'unsupported_concept',
    source: 'guard',
    structured_input: {},
    inherited_filters: {},
    overrides: [],
    ignored: [],
    notes: [],
  },
  answer: 'The dataset has no SLA or promised-delivery date, so an SLA breach cannot be computed.',
  caveats: [],
  query: null,
  forecast: null,
}

/** Route mocked responses by path, so a component under test hits the real client. */
export function mockApi(overrides: Record<string, unknown> = {}) {
  const routes: Record<string, unknown> = {
    '/api/meta': META,
    '/api/dashboard': DASHBOARD,
    '/api/orders': ORDERS,
    '/api/forecast': FORECAST,
    '/api/query': ASK_QUERY,
    ...overrides,
  }
  const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
    void init
    const path = url.split('?')[0]
    const body = routes[path]
    if (body === undefined) throw new Error(`unmocked path ${path}`)
    return { ok: true, json: async () => body } as Response
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}
