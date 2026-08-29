import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'

import { ASK_FORECAST, ASK_UNSUPPORTED, META, mockApi } from '../../test/fixtures'
import { AskAiTab } from './AskAiTab'

vi.mock('../../components/PlotlyChart', () => ({
  PlotlyChart: () => <div data-testid="chart" />,
  ForecastChart: () => <div data-testid="forecast-chart" />,
}))

afterEach(() => vi.unstubAllGlobals())

const FILTERS = { window: 'all_time', date_from: '', date_to: '', region: [], carrier: [] }

function renderTab() {
  render(<AskAiTab meta={META} filters={FILTERS} />)
}

test('asks nothing until the user submits', () => {
  const fetchMock = mockApi()
  renderTab()

  expect(fetchMock).not.toHaveBeenCalled()
})

test('renders the answer, the chart and the source rows', async () => {
  mockApi()
  renderTab()

  await userEvent.click(screen.getByRole('button', { name: 'Which carrier has the highest delay rate?' }))

  expect(await screen.findByText(/USPS has the highest delay rate/)).toBeInTheDocument()
  expect(screen.getByTestId('chart')).toBeInTheDocument()
  expect(screen.getByText('Source data')).toBeInTheDocument()
})

test('shows which tool ran and what the model produced', async () => {
  mockApi()
  renderTab()

  await userEvent.click(screen.getByRole('button', { name: /highest delay rate/ }))
  await screen.findByText('AI orchestration')

  expect(screen.getByText('Query Tool')).toBeInTheDocument()
  expect(screen.getByText(/Gemini interpreted the question/)).toBeInTheDocument()
  expect(screen.getByText(/"metric": "delay_rate"/)).toBeInTheDocument()
})

test('reports inherited dashboard filters', async () => {
  mockApi()
  renderTab()

  await userEvent.click(screen.getByRole('button', { name: /highest delay rate/ }))

  expect(await screen.findByText('Region: UK')).toBeInTheDocument()
})

test('shows the low-confidence caveat alongside the answer', async () => {
  mockApi()
  renderTab()

  await userEvent.click(screen.getByRole('button', { name: /highest delay rate/ }))

  expect(await screen.findByText(/fewer than 20 completed orders/)).toBeInTheDocument()
})

test('renders a forecast result and names why the model did not answer', async () => {
  mockApi({ '/api/query': ASK_FORECAST })
  renderTab()

  await userEvent.click(screen.getByRole('button', { name: /Predict demand for CRAYON/ }))

  expect(await screen.findByTestId('forecast-chart')).toBeInTheDocument()
  const banner = screen.getByRole('status')
  expect(banner).toHaveTextContent("Gemini's request quota is exhausted")
  expect(banner).toHaveTextContent('Dashboard, Data and Forecast tabs')
  expect(screen.getByText(/carrier, date range/)).toBeInTheDocument()
})

test('an unsupported question shows the reason and no data', async () => {
  mockApi({ '/api/query': ASK_UNSUPPORTED })
  renderTab()

  await userEvent.click(screen.getByRole('button', { name: /violated SLA/ }))

  expect(await screen.findByText(/no SLA or promised-delivery date/)).toBeInTheDocument()
  expect(screen.queryByTestId('chart')).not.toBeInTheDocument()
  expect(screen.queryByText('Source data')).not.toBeInTheDocument()
})

test('sends the dashboard filters with the question', async () => {
  const fetchMock = mockApi()
  render(<AskAiTab meta={META} filters={{ ...FILTERS, region: ['UK'], window: 'last_month' }} />)

  await userEvent.click(screen.getByRole('button', { name: /highest delay rate/ }))

  const body = JSON.parse(fetchMock.mock.calls.at(-1)?.[1]?.body as string)
  expect(body).toMatchObject({ region: ['UK'], window: 'last_month' })
})

test('states that the model never computes the numbers', () => {
  mockApi()
  renderTab()

  expect(screen.getByText(/never writes SQL, computes a number/)).toBeInTheDocument()
})
