import { vi } from 'vitest'

import type { DashboardResponse, MetaResponse, OrdersPage, QueryResult } from '../api/types'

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

/** Route mocked responses by path, so a component under test hits the real client. */
export function mockApi(overrides: Record<string, unknown> = {}) {
  const routes: Record<string, unknown> = {
    '/api/meta': META,
    '/api/dashboard': DASHBOARD,
    '/api/orders': ORDERS,
    ...overrides,
  }
  const fetchMock = vi.fn(async (url: string) => {
    const path = url.split('?')[0]
    const body = routes[path]
    if (body === undefined) throw new Error(`unmocked path ${path}`)
    return { ok: true, json: async () => body } as Response
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}
