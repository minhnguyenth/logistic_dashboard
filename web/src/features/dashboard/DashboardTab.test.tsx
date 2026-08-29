import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'

import { DASHBOARD, META, mockApi } from '../../test/fixtures'
import { DashboardTab } from './DashboardTab'

vi.mock('../../components/PlotlyChart', () => ({
  PlotlyChart: () => <div data-testid="chart" />,
}))

afterEach(() => vi.unstubAllGlobals())

const FILTERS = { window: 'all_time', date_from: '', date_to: '', region: [], carrier: [] }

function renderDashboard(onChange = vi.fn()) {
  mockApi()
  render(<DashboardTab meta={META} filters={FILTERS} onFiltersChange={onChange} />)
  return onChange
}

test('renders the KPI cards once the dashboard responds', async () => {
  renderDashboard()

  const totalCard = (await screen.findByText('Total orders')).closest('article')
  const rateCard = screen.getByText('On-time rate').closest('article')

  expect(totalCard).toHaveTextContent('400')
  expect(rateCard).toHaveTextContent('84.7%')
})

test('shows the denominator behind a rate so populations stay visible', async () => {
  renderDashboard()

  expect(await screen.findByText('over 359 orders')).toBeInTheDocument()
})

test('reconciles every status back to the total', async () => {
  renderDashboard()

  expect(await screen.findByText('Every order accounted for')).toBeInTheDocument()
  for (const label of ['Delivered', 'Delayed', 'In transit', 'Exception', 'Canceled']) {
    expect(screen.getByText(label)).toBeInTheDocument()
  }
  expect(screen.getByText('Total').closest('li')).toHaveTextContent('400')
})

test('names the low-confidence winner and the volume-qualified one', async () => {
  renderDashboard()
  const caveat = await screen.findByText(/ranks highest on 7 completed orders/)

  expect(caveat).toHaveTextContent('GLS')
  expect(caveat).toHaveTextContent('USPS')
})

test('opens the explainability panel with the metric and its filters', async () => {
  renderDashboard()
  const toggles = await screen.findAllByRole('button', { name: /How this was computed/ })

  await userEvent.click(toggles[1])

  expect(screen.getByText('On-time delivery rate')).toBeInTheDocument()
  expect(screen.getByText('Delivered ÷ (delivered + delayed).')).toBeInTheDocument()
  expect(screen.getByText('Region: UK')).toBeInTheDocument()
  expect(screen.getByText(/resolved against the dataset anchor/)).toBeInTheDocument()
})

test('does not offer status as a global filter', async () => {
  renderDashboard()
  await screen.findByText('Total orders')

  expect(screen.getByLabelText('Region')).toBeInTheDocument()
  expect(screen.getByLabelText('Carrier')).toBeInTheDocument()
  expect(screen.queryByLabelText('Status')).not.toBeInTheDocument()
})

test('reports a filter change to its container', async () => {
  const onChange = renderDashboard()
  await screen.findByText('Total orders')

  await userEvent.selectOptions(screen.getByLabelText('Region'), 'UK')

  expect(onChange).toHaveBeenCalledWith({ region: ['UK'] })
})

test('offers an explicit date range alongside the period preset', async () => {
  const onChange = renderDashboard()
  await screen.findByText('Total orders')

  await userEvent.type(screen.getByLabelText('From'), '2025-10-01')

  expect(screen.getByLabelText('To')).toBeInTheDocument()
  expect(onChange).toHaveBeenCalledWith({ date_from: '2025-10-01' })
})

test('does not caveat a chart whose top group has a healthy sample', async () => {
  // Order volume has no sample expression, so nothing is low confidence and the
  // caveat must stay away — it keys on low_confidence, not on label mismatch.
  mockApi({
    '/api/dashboard': {
      ...DASHBOARD,
      charts: [
        {
          key: 'orders_by_region',
          title: 'Orders by region',
          result: {
            ...DASHBOARD.charts[1].result,
            rows: [
              { label: 'US-E', bucket: null, value: 95, sample_size: null, low_confidence: false },
            ],
            headline: {
              label: 'US-W', bucket: null, value: 92, sample_size: null, low_confidence: false,
            },
          },
        },
      ],
    },
  })
  render(<DashboardTab meta={META} filters={FILTERS} onFiltersChange={vi.fn()} />)
  await screen.findByText('Total orders')

  expect(screen.queryByText(/too few to trust/)).not.toBeInTheDocument()
})

test('period options are humanised and not duplicated by an "All" entry', async () => {
  renderDashboard()
  await screen.findByText('Total orders')
  const period = screen.getByLabelText('Period') as HTMLSelectElement

  expect([...period.options].map((option) => option.text)).toEqual(['All time', 'Last month'])
})

test('each date input is bounded by the other so a range cannot be inverted', async () => {
  const onChange = vi.fn()
  mockApi()
  render(
    <DashboardTab
      meta={META}
      filters={{ ...FILTERS, date_from: '2025-06-01', date_to: '2025-09-30' }}
      onFiltersChange={onChange}
    />,
  )
  await screen.findByText('Total orders')

  expect(screen.getByLabelText('From')).toHaveAttribute('max', '2025-09-30')
  expect(screen.getByLabelText('To')).toHaveAttribute('min', '2025-06-01')
})
