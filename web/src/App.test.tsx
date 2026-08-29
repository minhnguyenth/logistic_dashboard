import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, test, vi } from 'vitest'

import App from './App'
import { mockApi } from './test/fixtures'

vi.mock('./components/PlotlyChart', () => ({
  // Plotly does not render in jsdom. Both exports must be stubbed: a partial
  // mock leaves the other undefined and the tab crashes on render.
  PlotlyChart: () => <div data-testid="chart" />,
  ForecastChart: () => <div data-testid="forecast-chart" />,
}))

afterEach(() => {
  vi.unstubAllGlobals()
  window.history.replaceState(null, '', '/')
})

const TAB_LABELS = ['Dashboard', 'Ask AI', 'Forecast', 'Data']

describe('App shell', () => {
  test('renders all four tab labels', () => {
    mockApi()
    render(<App />)

    for (const label of TAB_LABELS) {
      expect(screen.getByRole('tab', { name: label })).toBeInTheDocument()
    }
  })

  test('selects the Dashboard tab by default', () => {
    mockApi()
    render(<App />)

    expect(screen.getByRole('tab', { name: 'Dashboard' })).toHaveAttribute('aria-selected', 'true')
  })

  test('selects a different tab once it is clicked', async () => {
    mockApi()
    render(<App />)

    await userEvent.click(screen.getByRole('tab', { name: 'Forecast' }))

    expect(screen.getByRole('tab', { name: 'Forecast' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Dashboard' })).toHaveAttribute('aria-selected', 'false')
  })

  test('moves selection to the next tab on ArrowRight', async () => {
    mockApi()
    render(<App />)
    screen.getByRole('tab', { name: 'Dashboard' }).focus()

    await userEvent.keyboard('{ArrowRight}')

    expect(screen.getByRole('tab', { name: 'Ask AI' })).toHaveAttribute('aria-selected', 'true')
  })

  test('wraps from the last tab back to the first on ArrowRight', async () => {
    mockApi()
    render(<App />)
    await userEvent.click(screen.getByRole('tab', { name: 'Data' }))

    await userEvent.keyboard('{ArrowRight}')

    expect(screen.getByRole('tab', { name: 'Dashboard' })).toHaveAttribute('aria-selected', 'true')
  })

  test('shows the dataset anchor reported by the API, not a hardcoded constant', async () => {
    mockApi()
    render(<App />)

    expect(
      await screen.findByText('Relative dates anchored to 2025-12-30'),
    ).toBeInTheDocument()
  })

  test('keeps the active tab in the URL so a view can be shared', async () => {
    mockApi()
    render(<App />)

    await userEvent.click(screen.getByRole('tab', { name: 'Data' }))

    expect(new URLSearchParams(window.location.search).get('tab')).toBe('data')
  })

  test('surfaces an error instead of rendering an empty dashboard', async () => {
    vi.stubGlobal('fetch', vi.fn().mockResolvedValue({ ok: false, status: 503, statusText: 'down' }))
    render(<App />)

    expect(await screen.findByRole('alert')).toHaveTextContent('Could not reach the API')
  })

  test('keeps the main landmark instead of replacing it with the tabpanel role', () => {
    mockApi()
    render(<App />)

    // role="tabpanel" on <main> overrides the landmark and removes "skip to
    // main content" from assistive technology.
    expect(screen.getByRole('main')).toBeInTheDocument()
    expect(screen.getByRole('tabpanel')).toBeInTheDocument()
    expect(screen.getByRole('main')).not.toHaveAttribute('role', 'tabpanel')
  })

  test('every tab renders its own surface', async () => {
    mockApi()
    render(<App />)
    await screen.findByText('Total orders')

    await userEvent.click(screen.getByRole('tab', { name: 'Ask AI' }))
    await waitFor(() =>
      expect(screen.getByRole('tabpanel')).toHaveTextContent('never writes SQL'),
    )

    await userEvent.click(screen.getByRole('tab', { name: 'Forecast' }))
    await waitFor(() => expect(screen.getByLabelText('Horizon')).toBeInTheDocument())

    await userEvent.click(screen.getByRole('tab', { name: 'Data' }))
    await waitFor(() => expect(screen.getByText('Metric definitions')).toBeInTheDocument())
  })
})
