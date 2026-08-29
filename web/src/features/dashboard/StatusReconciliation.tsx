import type { QueryResult } from '../../api/types'
import { readTheme, titleCase } from '../../lib/format'

/**
 * Delivered + delayed does not equal total orders, and a reviewer doing that
 * arithmetic deserves to see where the remainder went rather than wondering.
 */
export function StatusReconciliation({ result }: { result: QueryResult }) {
  const total = result.rows.reduce((sum, row) => sum + (row.value ?? 0), 0)
  const { status, accent } = readTheme()

  return (
    <div className="reconcile">
      <span className="reconcile__title">Every order accounted for</span>
      <ul className="reconcile__list">
        {result.rows.map((row) => (
          <li key={row.label} className="reconcile__item">
            <span
              className="reconcile__swatch"
              style={{ background: status[row.label] ?? accent }}
              aria-hidden="true"
            />
            {titleCase(row.label)}
            <span className="reconcile__count metric">{row.value}</span>
          </li>
        ))}
        <li className="reconcile__item reconcile__item--total">
          Total<span className="reconcile__count metric">{total}</span>
        </li>
      </ul>
    </div>
  )
}
