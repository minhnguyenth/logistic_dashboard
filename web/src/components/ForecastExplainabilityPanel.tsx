import { useId, useState } from 'react'

import type { ForecastExplainability } from '../api/types'
import { titleCase } from '../lib/format'

/**
 * The forecast's account of itself, in the same shape the query panel uses.
 * A forecast has filters, a metric, a dimension and a computation path too;
 * publishing them only as prose left it the one surface a reviewer could not
 * inspect the way they inspect everything else.
 */
export function ForecastExplainabilityPanel({ explain }: { explain: ForecastExplainability }) {
  const [open, setOpen] = useState(false)
  const panelId = useId()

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

          <dt>Grouped by</dt>
          <dd>
            {titleCase(explain.dimension)}: {explain.target}
          </dd>

          <dt>Training window</dt>
          <dd>
            {explain.training_window.start} → {explain.training_window.end}
            <span className="explain__note">
              {explain.training_window.label} — {explain.history_points} monthly points.
            </span>
          </dd>

          <dt>Filters</dt>
          <dd>
            {Object.keys(explain.filters_applied).length === 0
              ? 'None — the full dataset'
              : Object.entries(explain.filters_applied)
                  .map(([field, values]) => `${titleCase(field)}: ${values.join(', ')}`)
                  .join(' · ')}
            <span className="explain__note">
              {explain.ignored_filters.join(' and ')} are deliberately not applied: demand is not
              carrier-specific, and clipping the training window would average the wrong months.
            </span>
          </dd>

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
            {explain.history_points} observed, {explain.forecast_points} forecast
          </dd>
        </dl>
      )}
    </div>
  )
}
