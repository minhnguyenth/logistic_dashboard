import { useState } from 'react'

import { askQuestion } from '../../api/client'
import type { AskResponse, DashboardFilters, MetaResponse } from '../../api/types'
import { DataTable } from '../../components/DataTable'
import { ExplainabilityPanel } from '../../components/ExplainabilityPanel'
import { ForecastExplainabilityPanel } from '../../components/ForecastExplainabilityPanel'
import { ForecastChart, PlotlyChart } from '../../components/PlotlyChart'
import { OrchestrationPanel } from './OrchestrationPanel'

const EXAMPLES = [
  'Which carrier has the highest delay rate?',
  'Show delayed orders by week for the last 3 months',
  'How many orders were delivered late last month?',
  'Predict demand for CRAYON for the next 4 months',
  'How much inventory should I plan for STICKER?',
  'Which carrier violated SLA?',
]

interface AskAiTabProps {
  meta: MetaResponse
  filters: DashboardFilters
}

export function AskAiTab({ meta, filters }: AskAiTabProps) {
  const [question, setQuestion] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState<Error | null>(null)
  const [response, setResponse] = useState<AskResponse | null>(null)

  async function submit(asked: string) {
    const text = asked.trim()
    if (!text || pending) return

    setPending(true)
    setError(null)
    try {
      setResponse(
        await askQuestion({
          question: text,
          window: filters.window,
          date_from: filters.date_from || null,
          date_to: filters.date_to || null,
          region: filters.region,
          carrier: filters.carrier,
        }),
      )
    } catch (caught) {
      setError(caught as Error)
    } finally {
      setPending(false)
    }
  }

  const query = response?.query
  const forecast = response?.forecast

  return (
    <div className="ask">
      <form
        className="ask__form"
        onSubmit={(event) => {
          event.preventDefault()
          void submit(question)
        }}
      >
        <label className="ask__field">
          <span className="visually-hidden">Ask a question about the logistics data</span>
          <input
            className="ask__input"
            type="text"
            maxLength={500}
            placeholder="Which carrier has the highest delay rate?"
            value={question}
            onChange={(event) => setQuestion(event.target.value)}
          />
        </label>
        <button type="submit" className="pager__button" disabled={pending || !question.trim()}>
          {pending ? 'Thinking…' : 'Ask'}
        </button>
      </form>

      <ul className="ask__examples">
        {EXAMPLES.map((example) => (
          <li key={example}>
            <button
              type="button"
              className="ask__chip"
              disabled={pending}
              onClick={() => {
                setQuestion(example)
                void submit(example)
              }}
            >
              {example}
            </button>
          </li>
        ))}
      </ul>

      <p className="ask__scope">
        Answers are computed by the same tools the dashboard uses. The model only chooses which
        tool to run and with what inputs — it never writes SQL, computes a number, or writes the
        answer sentence. Relative dates resolve against {meta.dataset.anchor}.
      </p>

      {error && (
        <p className="error" role="alert">
          Could not answer that. {error.message}
        </p>
      )}

      {response && (
        <div className="ask__result">
          <section className="card">
            <header className="card__header">
              <h3 className="card__title">Answer</h3>
            </header>
            <p className="ask__answer">{response.answer}</p>
            {response.caveats.length > 0 && (
              <ul className="ask__caveats">
                {response.caveats.map((caveat) => (
                  <li key={caveat}>{caveat}</li>
                ))}
              </ul>
            )}
          </section>

          <OrchestrationPanel orchestration={response.orchestration} />

          {query && (
            <section className="card">
              <header className="card__header">
                <h3 className="card__title">{query.explainability.metric_label}</h3>
              </header>
              <PlotlyChart result={query} />
              <ExplainabilityPanel explain={query.explainability} />
            </section>
          )}

          {forecast && (
            <section className="card">
              <header className="card__header">
                <h3 className="card__title">
                  {forecast.resolved_target} — observed and forecast
                </h3>
              </header>
              <ForecastChart result={forecast} />
              <p className="forecast__text">{forecast.methodology}</p>
              <ForecastExplainabilityPanel explain={forecast.explainability} />
            </section>
          )}

          {query && query.rows.length > 0 && (
            <section className="card">
              <header className="card__header">
                <h3 className="card__title">Source data</h3>
                <span className="pager__status tabular">
                  {query.explainability.total_rows} rows
                  {query.explainability.truncated
                    ? ` (limit ${query.explainability.row_limit})`
                    : ''}
                </span>
              </header>
              <DataTable
                columns={['label', 'value', 'sample_size', 'low_confidence']}
                rows={query.rows as unknown as Record<string, unknown>[]}
                caption="Rows behind this answer"
              />
            </section>
          )}
        </div>
      )}
    </div>
  )
}
