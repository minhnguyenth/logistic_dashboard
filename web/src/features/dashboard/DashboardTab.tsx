import { dashboardPath, get } from '../../api/client'
import type {
  DashboardFilters,
  DashboardItem,
  DashboardResponse,
  MetaResponse,
} from '../../api/types'
import { ExplainabilityPanel } from '../../components/ExplainabilityPanel'
import { KpiCard } from '../../components/KpiCard'
import { PlotlyChart } from '../../components/PlotlyChart'
import { useAsync } from '../../hooks/useAsync'
import { FilterBar } from './FilterBar'
import { StatusReconciliation } from './StatusReconciliation'

interface DashboardTabProps {
  meta: MetaResponse
  filters: DashboardFilters
  onFiltersChange: (changes: Partial<DashboardFilters>) => void
}

function ChartCard({ item }: { item: DashboardItem }) {
  const headline = item.result.headline
  const raw = item.result.rows[0]

  return (
    <section className="card">
      <header className="card__header">
        <h3 className="card__title">{item.title}</h3>
      </header>

      <PlotlyChart result={item.result} />

      {raw?.low_confidence && headline && headline.label !== raw.label && (
        <p className="card__caveat">
          <strong>{raw.label}</strong> ranks highest on {raw.sample_size} completed orders — too
          few to trust. With a large enough sample, <strong>{headline.label}</strong> leads on{' '}
          {headline.sample_size}.
        </p>
      )}

      <ExplainabilityPanel explain={item.result.explainability} />
    </section>
  )
}

export function DashboardTab({ meta, filters, onFiltersChange }: DashboardTabProps) {
  // The request path is the cache key, so a new filter cannot be added to one
  // without the other.
  const path = dashboardPath(filters)
  const { data, error, loading } = useAsync(() => get<DashboardResponse>(path), path)

  const status = data?.charts.find((chart) => chart.key === 'status_breakdown')

  return (
    <div className="dashboard">
      <FilterBar meta={meta} filters={filters} onChange={onFiltersChange} />

      {error && (
        <p className="error" role="alert">
          Could not load the dashboard. {error.message}
        </p>
      )}

      {!data && loading && <p className="loading">Loading dashboard…</p>}

      {data && (
        <div className={loading ? 'dashboard__body is-stale' : 'dashboard__body'}>
          <p className="dashboard__window">
            Showing {data.window.start} → {data.window.end}
            <span className="dashboard__anchor">
              relative dates resolve against {data.window.anchor}
            </span>
          </p>

          <div className="kpi-row">
            {data.kpis.map((item) => (
              <KpiCard key={item.key} item={item} />
            ))}
          </div>

          {status && <StatusReconciliation result={status.result} />}

          <div className="chart-grid">
            {data.charts.map((item) => (
              <ChartCard key={item.key} item={item} />
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
