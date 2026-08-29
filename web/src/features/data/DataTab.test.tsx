import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, expect, test, vi } from 'vitest'

import { META, mockApi } from '../../test/fixtures'
import { DataTab } from './DataTab'

afterEach(() => vi.unstubAllGlobals())

test('renders paginated rows once orders respond', async () => {
  mockApi()
  render(<DataTab meta={META} />)

  expect(await screen.findByText('ORD-0001')).toBeInTheDocument()
  expect(screen.getByText('ORD-0002')).toBeInTheDocument()
  expect(screen.getByText('1–25 of 400')).toBeInTheDocument()
})

test('disables Previous on the first page', async () => {
  mockApi()
  render(<DataTab meta={META} />)
  await screen.findByText('ORD-0001')

  expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled()
  expect(screen.getByRole('button', { name: 'Next' })).toBeEnabled()
})

test('requests the next page when Next is clicked', async () => {
  const fetchMock = mockApi()
  render(<DataTab meta={META} />)
  await screen.findByText('ORD-0001')

  await userEvent.click(screen.getByRole('button', { name: 'Next' }))

  expect(fetchMock.mock.calls.at(-1)?.[0]).toContain('page=2')
})

test('offers status as a local filter here, where it is safe', async () => {
  const fetchMock = mockApi()
  render(<DataTab meta={META} />)
  await screen.findByText('ORD-0001')

  await userEvent.selectOptions(screen.getByLabelText('Status'), 'delayed')

  expect(fetchMock.mock.calls.at(-1)?.[0]).toContain('status=delayed')
})

test('publishes the metric definitions the dashboard uses', async () => {
  mockApi()
  render(<DataTab meta={META} />)

  expect(screen.getByText('On-time delivery rate')).toBeInTheDocument()
  expect(screen.getByText(/fewer than 20 completed orders/)).toBeInTheDocument()
})

test('offers no way to edit a row', async () => {
  mockApi()
  render(<DataTab meta={META} />)
  await screen.findByText('ORD-0001')

  const table = screen.getByRole('table')
  expect(table.querySelectorAll('input, textarea, [contenteditable]')).toHaveLength(0)
})

test('reports an empty result honestly rather than as "1-0 of 0"', async () => {
  mockApi({
    '/api/orders': {
      rows: [],
      pagination: { page: 1, page_size: 25, total_rows: 0, total_pages: 0 },
    },
  })
  render(<DataTab meta={META} />)

  expect(await screen.findByText('0 of 0')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled()
})
