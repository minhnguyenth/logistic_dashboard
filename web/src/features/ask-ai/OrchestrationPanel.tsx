import type { Degradation, Orchestration } from '../../api/types'
import { titleCase } from '../../lib/format'

const SOURCE_LABEL: Record<Orchestration['source'], string> = {
  gemini: 'Gemini interpreted the question',
  fallback: 'Deterministic classifier',
  guard: 'Answered before interpretation by a deterministic guard',
}

/** Why the model did not answer. "Unavailable" for all of these would send a
 *  reader to check the wrong thing — a spent quota is not a broken key. */
const DEGRADATION_LABEL: Record<Degradation, string> = {
  no_api_key: 'No Gemini API key is configured',
  quota_exhausted: "Gemini's request quota is exhausted",
  timeout: 'Gemini took too long to respond',
  invalid_output: 'Gemini returned something unusable',
}

/**
 * Shows how the question was routed. The point of the tab is that the
 * orchestration is inspectable, not hidden behind a chat bubble — so the route,
 * the tool, what the model actually produced, and which filters were inherited
 * are all on screen.
 */
export function OrchestrationPanel({ orchestration }: { orchestration: Orchestration }) {
  const { route, tool, intent, source, degraded, structured_input: structured } = orchestration
  const inherited = Object.entries(orchestration.inherited_filters)

  return (
    <section className="card orchestration">
      <header className="card__header">
        <h3 className="card__title">AI orchestration</h3>
        <span className={`badge badge--${source}`}>{SOURCE_LABEL[source]}</span>
      </header>

      {degraded && (
        <p className="card__caveat" role="status">
          <strong>{DEGRADATION_LABEL[degraded]}.</strong> This answer came from the
          deterministic classifier instead. The Dashboard, Data and Forecast tabs do not use
          the model and are unaffected.
        </p>
      )}

      <dl className="explain__panel orchestration__grid">
        <dt>Route</dt>
        <dd>{titleCase(route)}</dd>

        {tool && (
          <>
            <dt>Tool selected</dt>
            <dd>{tool === 'query' ? 'Query Tool' : 'Forecasting Tool'}</dd>
          </>
        )}

        {intent && (
          <>
            <dt>Intent</dt>
            <dd>{intent}</dd>
          </>
        )}

        {Object.keys(structured).length > 0 && (
          <>
            <dt>Structured input</dt>
            <dd>
              <pre className="orchestration__json">{JSON.stringify(structured, null, 2)}</pre>
            </dd>
          </>
        )}

        {inherited.length > 0 && (
          <>
            <dt>Inherited filters</dt>
            <dd>{inherited.map(([f, v]) => `${titleCase(f)}: ${v.join(', ')}`).join(' · ')}</dd>
          </>
        )}

        {orchestration.overrides.length > 0 && (
          <>
            <dt>Overrides</dt>
            <dd>{orchestration.overrides.join(' · ')}</dd>
          </>
        )}

        {orchestration.ignored.length > 0 && (
          <>
            <dt>Ignored</dt>
            <dd>
              {orchestration.ignored.join(', ')}
              <span className="explain__note">
                A forecast is demand over time; a carrier filter and a dashboard date range
                would train the average on the wrong months.
              </span>
            </dd>
          </>
        )}

        {orchestration.notes.length > 0 && (
          <>
            <dt>Notes</dt>
            <dd>{orchestration.notes.join(' ')}</dd>
          </>
        )}
      </dl>
    </section>
  )
}
