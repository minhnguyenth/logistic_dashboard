import type { KeyboardEvent } from 'react'

export interface TabDefinition {
  id: string
  label: string
}

interface TabNavProps {
  tabs: readonly TabDefinition[]
  activeId: string
  onSelect: (id: string) => void
}

/**
 * Tablist following the WAI-ARIA pattern: roving arrow-key navigation, with
 * `aria-selected` driving both styling and assistive-technology state.
 */
export function TabNav({ tabs, activeId, onSelect }: TabNavProps) {
  function handleKeyDown(event: KeyboardEvent<HTMLButtonElement>) {
    const offset = event.key === 'ArrowRight' ? 1 : event.key === 'ArrowLeft' ? -1 : 0
    if (offset === 0) return

    event.preventDefault()
    const current = tabs.findIndex((tab) => tab.id === activeId)
    const next = tabs[(current + offset + tabs.length) % tabs.length]
    onSelect(next.id)
    document.getElementById(`tab-${next.id}`)?.focus()
  }

  return (
    <div className="tab-nav" role="tablist" aria-label="Analytics views">
      {tabs.map((tab) => {
        const isActive = tab.id === activeId
        return (
          <button
            key={tab.id}
            id={`tab-${tab.id}`}
            type="button"
            role="tab"
            className="tab-nav__tab"
            aria-selected={isActive}
            aria-controls={`panel-${tab.id}`}
            tabIndex={isActive ? 0 : -1}
            onClick={() => onSelect(tab.id)}
            onKeyDown={handleKeyDown}
          >
            {tab.label}
          </button>
        )
      })}
    </div>
  )
}
