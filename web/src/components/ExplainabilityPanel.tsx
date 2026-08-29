import { useId, useState } from 'react'

import type { Explainability } from '../api/types'
import { titleCase } from '../lib/format'

/**
 * The same panel behind every KPI and chart. The spec requires filters,
 * metrics, dimensions and the query plan for *every* answer, so this is one
 * component reused rather than per-surface prose.
 */
export function ExplainabilityPanel({ explain }: { explain: Explainability }) {
  const [open, setOpen] = useState(false)
  const panelId = useId()
  const filters = Object.entries(explain.filters_applied)

  return (
    <div className="explain">
      <button
        type="button"
        className="explain__toggle"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        <span aria-hidden="true">ⓘ</span> {open ? 'Hide' : 'How this was computed'}
      </button>

      {open && (
        <dl className="explain__panel" id={panelId}>
          <dt>Metric</dt>
          <dd>
            {explain.metric_label}
            <span className="explain__note">{explain.metric_definition}</span>
          </dd>

          <dt>Time range</dt>
          <dd>
            {explain.resolved_window.start} → {explain.resolved_window.end}
            <span className="explain__note">
              {explain.resolved_window.label}, resolved against the dataset anchor{' '}
              {explain.resolved_window.anchor} rather than today.
            </span>
          </dd>

          {explain.dimension && (
            <>
              <dt>Grouped by</dt>
              <dd>{titleCase(explain.dimension)}</dd>
            </>
          )}

          {explain.granularity && (
            <>
              <dt>Bucketed by</dt>
              <dd>{titleCase(explain.granularity)}</dd>
            </>
          )}

          <dt>Filters</dt>
          <dd>
            {filters.length === 0
              ? 'None — the full dataset'
              : filters.map(([f, v]) => `${titleCase(f)}: ${v.join(', ')}`).join(' · ')}
          </dd>

          {explain.denominator && (
            <>
              <dt>Denominator</dt>
              <dd>
                <code>{explain.denominator}</code>
                {explain.sample_threshold !== null && (
                  <span className="explain__note">
                    Groups below {explain.sample_threshold} completed orders are shown but
                    marked low confidence and excluded from the headline answer.
                  </span>
                )}
              </dd>
            </>
          )}

          <dt>Query plan</dt>
          <dd>
            <ol className="explain__plan">
              {explain.query_plan.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ol>
          </dd>

          <dt>Rows</dt>
          <dd>
            {explain.total_rows}
            {explain.truncated && (
              <span className="explain__note explain__note--warn">
                Limited to {explain.row_limit}; more groups exist than are shown.
              </span>
            )}
          </dd>
        </dl>
      )}
    </div>
  )
}
