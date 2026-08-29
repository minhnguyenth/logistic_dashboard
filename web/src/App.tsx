import { useState } from 'react'

import { TabNav, type TabDefinition } from './components/TabNav'
import { DATASET_ANCHOR, DATASET_START } from './config'
import { AskAiTab } from './features/ask-ai/AskAiTab'
import { DashboardTab } from './features/dashboard/DashboardTab'
import { DataTab } from './features/data/DataTab'
import { ForecastTab } from './features/forecast/ForecastTab'

const TABS = [
  { id: 'dashboard', label: 'Dashboard' },
  { id: 'ask-ai', label: 'Ask AI' },
  { id: 'forecast', label: 'Forecast' },
  { id: 'data', label: 'Data' },
] as const satisfies readonly TabDefinition[]

const PANELS: Record<string, () => React.ReactElement> = {
  dashboard: DashboardTab,
  'ask-ai': AskAiTab,
  forecast: ForecastTab,
  data: DataTab,
}

export default function App() {
  const [activeId, setActiveId] = useState<string>(TABS[0].id)
  const ActivePanel = PANELS[activeId]

  return (
    <div className="app">
      <header className="app__header">
        <h1 className="app__title">Logistics Intelligence</h1>
        <p className="app__meta">
          <span className="app__meta-item">
            Dataset {DATASET_START} to {DATASET_ANCHOR}
          </span>
          <span className="app__meta-item">
            Relative dates anchored to {DATASET_ANCHOR}
          </span>
        </p>
      </header>

      <nav className="app__nav">
        <TabNav tabs={TABS} activeId={activeId} onSelect={setActiveId} />
      </nav>

      <main
        className="app__main"
        id={`panel-${activeId}`}
        role="tabpanel"
        aria-labelledby={`tab-${activeId}`}
      >
        <ActivePanel />
      </main>
    </div>
  )
}
