import { META_PATH, get } from './api/client'
import type { DashboardFilters, MetaResponse } from './api/types'
import { TabNav, type TabDefinition } from './components/TabNav'
import { AskAiTab } from './features/ask-ai/AskAiTab'
import { DashboardTab } from './features/dashboard/DashboardTab'
import { DataTab } from './features/data/DataTab'
import { ForecastTab } from './features/forecast/ForecastTab'
import { useAsync } from './hooks/useAsync'
import { useUrlState } from './hooks/useUrlState'

const TABS = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'ask-ai', label: 'Ask AI' },
  { id: 'forecast', label: 'Forecast' },
  { id: 'data', label: 'Data' },
] as const satisfies readonly TabDefinition[]

export default function App() {
  const { params, update } = useUrlState()
  const meta = useAsync(() => get<MetaResponse>(META_PATH), META_PATH)

  const activeId = TABS.some((tab) => tab.id === params.get('tab'))
    ? (params.get('tab') as string)
    : TABS[0].id

  const filters: DashboardFilters = {
    window: params.get('window') ?? 'all_time',
    date_from: params.get('date_from') ?? '',
    date_to: params.get('date_to') ?? '',
    region: params.getAll('region'),
    carrier: params.getAll('carrier'),
  }

  const dataset = meta.data?.dataset

  return (
    <div className="app">
      <header className="app__header">
        <h1 className="app__title">Logistics Intelligence</h1>
        {dataset && (
          <p className="app__meta">
            <span className="app__meta-item">
              Dataset {dataset.first_order_date} to {dataset.last_order_date}
            </span>
            <span className="app__meta-item">
              Relative dates anchored to {dataset.anchor}
            </span>
          </p>
        )}
      </header>

      <nav className="app__nav">
        <TabNav tabs={TABS} activeId={activeId} onSelect={(tab) => update({ tab })} />
      </nav>

      {/* The tabpanel role goes on an inner element: putting it on <main>
          replaces the main landmark, so "skip to main content" disappears. */}
      <main className="app__main">
        <div id={`panel-${activeId}`} role="tabpanel" aria-labelledby={`tab-${activeId}`}>
        {meta.error && (
          <p className="error" role="alert">
            Could not reach the API. {meta.error.message}
          </p>
        )}
        {!meta.data && meta.loading && <p className="loading">Loading…</p>}

        {meta.data && activeId === 'dashboard' && (
          <DashboardTab
            meta={meta.data}
            filters={filters}
            onFiltersChange={(changes) => update(changes as Record<string, string | string[]>)}
          />
        )}
        {meta.data && activeId === 'data' && <DataTab meta={meta.data} />}
          {meta.data && activeId === 'ask-ai' && (
            <AskAiTab meta={meta.data} filters={filters} />
          )}
          {meta.data && activeId === 'forecast' && <ForecastTab meta={meta.data} />}
        </div>
      </main>
    </div>
  )
}
