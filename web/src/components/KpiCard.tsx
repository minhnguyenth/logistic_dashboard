import type { DashboardItem } from '../api/types'
import { formatValue } from '../lib/format'
import { ExplainabilityPanel } from './ExplainabilityPanel'

/**
 * Each card shows the sample behind its number. Average delivery time and the
 * on-time rate are computed over deliberately different populations (370 vs
 * 359 orders), and printing both denominators is what keeps that visible
 * rather than something a reader has to infer.
 */
export function KpiCard({ item }: { item: DashboardItem }) {
  const row = item.result.rows[0]
  const explain = item.result.explainability

  return (
    <article className="kpi">
      <h3 className="kpi__label">{item.title}</h3>
      <p className="kpi__value metric">{formatValue(row?.value ?? null, explain.unit)}</p>
      <p className="kpi__sample">
        {row?.sample_size != null ? `over ${row.sample_size} orders` : ' '}
      </p>
      <ExplainabilityPanel explain={explain} />
    </article>
  )
}
