import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'

import { META, SKU_FALLBACK_FORECAST, mockApi } from '../../test/fixtures'
import { ForecastTab } from './ForecastTab'

vi.mock('../../components/PlotlyChart', () => ({
  ForecastChart: () => <div data-testid="forecast-chart" />,
}))

afterEach(() => vi.unstubAllGlobals())

test('renders the chart, table, recommendation and methodology', async () => {
  mockApi()
  render(<ForecastTab meta={META} />)

  expect(await screen.findByTestId('forecast-chart')).toBeInTheDocument()
  expect(screen.getByText(/Plan about 25 units of CRAYON/)).toBeInTheDocument()
  expect(screen.getByText('2026-01')).toBeInTheDocument()
  expect(screen.getByText(/trailing 3-month moving average/)).toBeInTheDocument()
})

test('shows the buffer column against the requested percentage', async () => {
  mockApi()
  render(<ForecastTab meta={META} />)

  expect(await screen.findByText('Buffer (15%)')).toBeInTheDocument()
  expect(screen.getByText('13.0')).toBeInTheDocument()
})

test('states the SKU fallback rather than silently forecasting a category', async () => {
  mockApi({ '/api/forecast': SKU_FALLBACK_FORECAST })
  render(<ForecastTab meta={META} />)

  expect(await screen.findByRole('status')).toHaveTextContent(
    'CRAYON-0008 has orders in 2 of the dataset',
  )
})

test('swaps the category picker for a SKU input', async () => {
  mockApi()
  render(<ForecastTab meta={META} />)
  await screen.findByTestId('forecast-chart')

  await userEvent.selectOptions(screen.getByLabelText('Target type'), 'sku')

  expect(screen.getByLabelText('SKU')).toBeInTheDocument()
  expect(screen.queryByLabelText('Category')).not.toBeInTheDocument()
})

test('requests a forecast only once the form is submitted', async () => {
  const fetchMock = mockApi()
  render(<ForecastTab meta={META} />)
  await screen.findByTestId('forecast-chart')
  const before = fetchMock.mock.calls.length

  await userEvent.selectOptions(screen.getByLabelText('Horizon'), '6')
  expect(fetchMock.mock.calls.length).toBe(before)

  await userEvent.click(screen.getByRole('button', { name: 'Run forecast' }))

  expect(fetchMock.mock.calls.at(-1)?.[0]).toContain('horizon=6')
})

test('explains an unknown target instead of showing a raw error', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue({ ok: false, status: 404, statusText: 'Not Found' }),
  )
  render(<ForecastTab meta={META} />)

  expect(await screen.findByRole('alert')).toHaveTextContent('No category named')
})
