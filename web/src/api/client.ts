import type {
  AskRequest,
  AskResponse,
  DashboardFilters,
  ForecastRequest,
  ForecastResult,
  DashboardResponse,
  HealthResponse,
  MetaResponse,
  OrderFilters,
  OrdersPage,
} from './types'

/**
 * Paths are relative so the same code works locally (Vite proxies `/api` to
 * uvicorn) and on Vercel (the Python function owns `/api`).
 */
export async function get<T>(path: string): Promise<T> {
  const response = await fetch(path, { headers: { Accept: 'application/json' } })

  if (!response.ok) {
    throw new Error(`Request to ${path} failed: ${response.status} ${response.statusText}`)
  }

  return (await response.json()) as T
}

export async function post<T>(path: string, body: unknown): Promise<T> {
  const response = await fetch(path, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: JSON.stringify(body),
  })

  if (!response.ok) {
    throw new Error(`Request to ${path} failed: ${response.status} ${response.statusText}`)
  }

  return (await response.json()) as T
}

function query(entries: Record<string, string | string[] | number | undefined>): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(entries)) {
    if (value === undefined || value === '') continue
    if (Array.isArray(value)) value.forEach((v) => params.append(key, v))
    else params.set(key, String(value))
  }
  const search = params.toString()
  return search ? `?${search}` : ''
}

/**
 * Paths are built rather than fetched directly so callers can pass the same
 * string to `useAsync` as both the request and its cache key. One encoding of
 * the inputs, so adding a filter cannot leave a stale key behind.
 */
export const HEALTH_PATH = '/api/health'
export const META_PATH = '/api/meta'

export function dashboardPath(filters: DashboardFilters): string {
  return `/api/dashboard${query({ ...filters })}`
}

export function ordersPath(page: number, pageSize: number, filters: OrderFilters): string {
  return `/api/orders${query({ page, page_size: pageSize, ...filters })}`
}

export function forecastPath(request: ForecastRequest): string {
  return `/api/forecast${query({ ...request })}`
}

export const fetchForecast = (request: ForecastRequest) =>
  get<ForecastResult>(forecastPath(request))

export const fetchHealth = () => get<HealthResponse>(HEALTH_PATH)
export const fetchMeta = () => get<MetaResponse>(META_PATH)
export const fetchDashboard = (filters: DashboardFilters) =>
  get<DashboardResponse>(dashboardPath(filters))
export const fetchOrders = (page: number, pageSize: number, filters: OrderFilters) =>
  get<OrdersPage>(ordersPath(page, pageSize, filters))

export const askQuestion = (request: AskRequest) => post<AskResponse>('/api/query', request)
