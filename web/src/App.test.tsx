import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, test } from 'vitest'

import App from './App'

const TAB_LABELS = ['Dashboard', 'Ask AI', 'Forecast', 'Data']

describe('App shell', () => {
  test('renders all four tab labels', () => {
    render(<App />)

    for (const label of TAB_LABELS) {
      expect(screen.getByRole('tab', { name: label })).toBeInTheDocument()
    }
  })

  test('selects the Dashboard tab by default', () => {
    render(<App />)

    expect(screen.getByRole('tab', { name: 'Dashboard' })).toHaveAttribute('aria-selected', 'true')
  })

  test('selects a different tab once it is clicked', async () => {
    render(<App />)

    await userEvent.click(screen.getByRole('tab', { name: 'Forecast' }))

    expect(screen.getByRole('tab', { name: 'Forecast' })).toHaveAttribute('aria-selected', 'true')
    expect(screen.getByRole('tab', { name: 'Dashboard' })).toHaveAttribute('aria-selected', 'false')
  })

  test.each(TAB_LABELS)('renders the %s panel body when that tab is selected', async (label) => {
    render(<App />)

    await userEvent.click(screen.getByRole('tab', { name: label }))

    expect(screen.getByRole('tabpanel')).toHaveTextContent(label)
  })

  test('moves selection to the next tab on ArrowRight', async () => {
    render(<App />)
    screen.getByRole('tab', { name: 'Dashboard' }).focus()

    await userEvent.keyboard('{ArrowRight}')

    expect(screen.getByRole('tab', { name: 'Ask AI' })).toHaveAttribute('aria-selected', 'true')
  })

  test('wraps from the last tab back to the first on ArrowRight', async () => {
    render(<App />)
    await userEvent.click(screen.getByRole('tab', { name: 'Data' }))

    await userEvent.keyboard('{ArrowRight}')

    expect(screen.getByRole('tab', { name: 'Dashboard' })).toHaveAttribute('aria-selected', 'true')
  })

  test('shows the dataset anchor so relative dates are never ambiguous', () => {
    render(<App />)

    expect(screen.getByText('Relative dates anchored to 2025-12-30')).toBeInTheDocument()
  })
})
