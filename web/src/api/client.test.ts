import { afterEach, expect, test, vi } from 'vitest'

import { fetchHealth } from './client'

afterEach(() => {
  vi.unstubAllGlobals()
})

test('requests the health endpoint and returns its payload', async () => {
  const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({ status: 'ok' }) })
  vi.stubGlobal('fetch', fetchMock)

  const result = await fetchHealth()

  expect(fetchMock.mock.calls[0][0]).toBe('/api/health')
  expect(result).toEqual({ status: 'ok' })
})

test('throws an error naming the status code when the request fails', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue({ ok: false, status: 503, statusText: 'Service Unavailable' }),
  )

  await expect(fetchHealth()).rejects.toThrow('503')
})
