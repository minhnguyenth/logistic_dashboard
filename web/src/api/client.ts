import type { HealthResponse } from './types'

/**
 * Paths are relative so the same code works locally (Vite proxies `/api` to
 * uvicorn) and on Vercel (the Python function owns `/api`).
 */
async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, { headers: { Accept: 'application/json' }, ...init })

  if (!response.ok) {
    throw new Error(`Request to ${path} failed: ${response.status} ${response.statusText}`)
  }

  return (await response.json()) as T
}

export function fetchHealth(): Promise<HealthResponse> {
  return request<HealthResponse>('/api/health')
}
