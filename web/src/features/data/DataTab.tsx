import { useState } from 'react'

import { get, ordersPath } from '../../api/client'
import type { MetaResponse, OrderFilters, OrdersPage } from '../../api/types'
import { DataTable } from '../../components/DataTable'
import { SelectFilter } from '../../components/SelectFilter'
import { useAsync } from '../../hooks/useAsync'

const PAGE_SIZE = 25
const COLUMNS = [
  'order_id',
  'order_date',
  'delivery_date',
  'status',
  'carrier',
  'origin_city',
  'destination_city',
  'product_category',
  'quantity',
  'order_value_usd',
  'region',
  'warehouse',
  'is_late',
  'delivery_days',
]

const EMPTY: OrderFilters = { status: '', product_category: '', warehouse: '' }

export function DataTab({ meta }: { meta: MetaResponse }) {
  const [filters, setFilters] = useState<OrderFilters>(EMPTY)
  const [page, setPage] = useState(1)
  const path = ordersPath(page, PAGE_SIZE, filters)
  const { data, error, loading } = useAsync(() => get<OrdersPage>(path), path)

  function applyFilters(next: OrderFilters) {
    setFilters(next)
    setPage(1)
  }

  const pagination = data?.pagination

  return (
    <div className="data-tab">
      <section className="card">
        <h3 className="card__title">Metric definitions</h3>
        <dl className="definitions">
          {meta.metrics.map((metric) => (
            <div key={metric.key} className="definitions__row">
              <dt>{metric.label}</dt>
              <dd>{metric.definition}</dd>
            </div>
          ))}
        </dl>
        <p className="definitions__note">
          Groups with fewer than {meta.min_sample_size} completed orders are shown but marked low
          confidence and excluded from headline rankings.
        </p>
      </section>

      <section className="card">
        <header className="card__header">
          <h3 className="card__title">Orders</h3>
          <div className="filter-bar filter-bar--inline">
            <SelectFilter
              label="Status"
              value={filters.status}
              options={meta.filter_values.status ?? []}
              onChange={(value) => applyFilters({ ...filters, status: value })}
            />
            <SelectFilter
              label="Category"
              value={filters.product_category}
              options={meta.filter_values.product_category ?? []}
              onChange={(value) => applyFilters({ ...filters, product_category: value })}
            />
            <SelectFilter
              label="Warehouse"
              value={filters.warehouse}
              options={meta.filter_values.warehouse ?? []}
              onChange={(value) => applyFilters({ ...filters, warehouse: value })}
            />
          </div>
        </header>

        {error && (
          <p className="error" role="alert">
            Could not load orders. {error.message}
          </p>
        )}
        {!data && loading && <p className="loading">Loading orders…</p>}

        {data && pagination && (
          <>
            <DataTable columns={COLUMNS} rows={data.rows} caption="Read-only order records" />
            <div className="pager">
              <span className="pager__status tabular">
                {pagination.total_rows === 0
                  ? '0 of 0'
                  : `${(pagination.page - 1) * pagination.page_size + 1}–${Math.min(
                      pagination.page * pagination.page_size,
                      pagination.total_rows,
                    )} of ${pagination.total_rows}`}
              </span>
              <button
                type="button"
                className="pager__button"
                disabled={pagination.page <= 1}
                onClick={() => setPage((p) => p - 1)}
              >
                Previous
              </button>
              <button
                type="button"
                className="pager__button"
                disabled={pagination.page >= pagination.total_pages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </button>
            </div>
          </>
        )}
      </section>
    </div>
  )
}
