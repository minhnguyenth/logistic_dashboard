export interface HealthResponse {
  status: string
}

export type ChartType = 'value' | 'bar' | 'line' | 'pie'
export type Unit = 'count' | 'rate' | 'days' | 'currency'

export interface ResolvedWindow {
  start: string
  end: string
  anchor: string
  label: string
}

export interface Explainability {
  metric: string
  metric_label: string
  metric_definition: string
  unit: Unit
  dimension: string | null
  granularity: string | null
  denominator: string | null
  sample_threshold: number | null
  resolved_window: ResolvedWindow
  filters_applied: Record<string, string[]>
  query_plan: string[]
  row_limit: number
  total_rows: number
  truncated: boolean
}

export interface ResultRow {
  label: string
  bucket: string | null
  value: number | null
  sample_size: number | null
  low_confidence: boolean
}

export interface ChartConfig {
  chart_type: ChartType
  x: string | null
  y: string
  series: string | null
}

export interface QueryResult {
  rows: ResultRow[]
  chart: ChartConfig
  explainability: Explainability
  headline: ResultRow | null
}

export interface DashboardItem {
  key: string
  title: string
  result: QueryResult
}

export interface DashboardResponse {
  window: ResolvedWindow
  kpis: DashboardItem[]
  charts: DashboardItem[]
}

export interface MetricInfo {
  key: string
  label: string
  unit: Unit
  definition: string
  denominator: string | null
}

export interface MetaResponse {
  dataset: {
    first_order_date: string
    last_order_date: string
    anchor: string
    note: string
  }
  metrics: MetricInfo[]
  dimensions: Record<string, string>
  granularities: string[]
  relative_windows: string[]
  filter_values: Record<string, string[]>
  min_sample_size: number
}

export interface OrdersPage {
  rows: Record<string, unknown>[]
  pagination: {
    page: number
    page_size: number
    total_rows: number
    total_pages: number
  }
}

export interface DashboardFilters {
  window: string
  date_from: string
  date_to: string
  region: string[]
  carrier: string[]
}

export interface OrderFilters {
  status: string
  product_category: string
  warehouse: string
}

export interface HistoryPoint {
  month: string
  quantity: number
}

export interface ForecastPoint {
  month: string
  forecast_quantity: number
  buffer_units: number
  recommended_inventory: number
}

export interface ForecastResult {
  requested_target: string
  requested_target_type: 'category' | 'sku'
  resolved_target: string
  resolved_target_type: 'category' | 'sku'
  horizon: number
  window: number
  method: string
  history: HistoryPoint[]
  forecast: ForecastPoint[]
  recommendation: {
    buffer_pct: number
    total_forecast: number
    total_recommended: number
    text: string
  }
  methodology: string
  fallback: {
    requested_target: string
    observed_months: number
    required_months: number
    reason: string
  } | null
  chart: ForecastChartConfig
  explainability: ForecastExplainability
}

export interface ForecastExplainability {
  metric: string
  metric_label: string
  metric_definition: string
  dimension: string
  target: string
  training_window: ResolvedWindow
  filters_applied: Record<string, string[]>
  ignored_filters: string[]
  query_plan: string[]
  history_points: number
  forecast_points: number
}

export interface ForecastChartConfig {
  chart_type: 'line'
  x: string
  y: string
  series: string
}

export interface ForecastRequest {
  target_type: 'category' | 'sku'
  target: string
  horizon: number
  buffer_pct: number
}

export type Route = 'query' | 'forecast' | 'clarification' | 'unsupported'

export type Degradation = 'no_api_key' | 'quota_exhausted' | 'timeout' | 'invalid_output'

export interface Orchestration {
  route: Route
  degraded: Degradation | null
  tool: 'query' | 'forecast' | null
  intent: string
  source: 'gemini' | 'fallback' | 'guard'
  structured_input: Record<string, unknown>
  inherited_filters: Record<string, string[]>
  overrides: string[]
  ignored: string[]
  notes: string[]
}

export interface AskResponse {
  question: string
  orchestration: Orchestration
  answer: string
  caveats: string[]
  query: QueryResult | null
  forecast: ForecastResult | null
}

export interface AskRequest {
  question: string
  window: string
  date_from: string | null
  date_to: string | null
  region: string[]
  carrier: string[]
}
