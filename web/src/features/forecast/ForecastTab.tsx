import { useState } from 'react'

import { forecastPath, get } from '../../api/client'
import type { ForecastRequest, ForecastResult, MetaResponse } from '../../api/types'
import { ForecastExplainabilityPanel } from '../../components/ForecastExplainabilityPanel'
import { ForecastChart } from '../../components/PlotlyChart'
import { SelectFilter } from '../../components/SelectFilter'
import { useAsync } from '../../hooks/useAsync'

const HORIZONS = ['1', '2', '3', '4', '6', '12']
const BUFFERS = ['0', '10', '15', '20', '25']

function defaultRequest(meta: MetaResponse): ForecastRequest {
  return {
    target_type: 'category',
    target: meta.filter_values.product_category?.[0] ?? 'CRAYON',
    horizon: 4,
    buffer_pct: 15,
  }
}

/**
 * The manual forecast surface. It calls the Forecasting Tool directly, so it
 * keeps working when the language model is unavailable — and gives a reviewer
 * a deterministic way to check the same tool the Ask AI tab routes to.
 */
export function ForecastTab({ meta }: { meta: MetaResponse }) {
  const [draft, setDraft] = useState<ForecastRequest>(() => defaultRequest(meta))
  const [submitted, setSubmitted] = useState<ForecastRequest>(() => defaultRequest(meta))

  const path = forecastPath(submitted)
  const { data, error, loading } = useAsync(() => get<ForecastResult>(path), path)

  return (
    <div className="forecast">
      <form
        className="filter-bar"
        onSubmit={(event) => {
          event.preventDefault()
          setSubmitted(draft)
        }}
      >
        <SelectFilter
          label="Target type"
          value={draft.target_type}
          options={['category', 'sku']}
          includeAll={false}
          formatOption={(option) => (option === 'sku' ? 'SKU' : 'Product category')}
          onChange={(value) =>
            setDraft({
              ...draft,
              target_type: value as ForecastRequest['target_type'],
              target: value === 'category' ? defaultRequest(meta).target : '',
            })
          }
        />

        {draft.target_type === 'category' ? (
          <SelectFilter
            label="Category"
            value={draft.target}
            options={meta.filter_values.product_category ?? []}
            includeAll={false}
            onChange={(target) => setDraft({ ...draft, target })}
          />
        ) : (
          <label className="filter">
            <span className="filter__label">SKU</span>
            <input
              className="filter__control"
              type="text"
              placeholder="CRAYON-0008"
              value={draft.target}
              onChange={(event) => setDraft({ ...draft, target: event.target.value })}
            />
          </label>
        )}

        <SelectFilter
          label="Horizon"
          value={String(draft.horizon)}
          options={HORIZONS}
          includeAll={false}
          formatOption={(option) => `${option} month${option === '1' ? '' : 's'}`}
          onChange={(value) => setDraft({ ...draft, horizon: Number(value) })}
        />

        <SelectFilter
          label="Inventory buffer"
          value={String(draft.buffer_pct)}
          options={BUFFERS}
          includeAll={false}
          formatOption={(option) => `${option}%`}
          onChange={(value) => setDraft({ ...draft, buffer_pct: Number(value) })}
        />

        <button type="submit" className="pager__button" disabled={!draft.target}>
          Run forecast
        </button>
      </form>

      {error && (
        <p className="error" role="alert">
          {error.message.includes('404')
            ? `No ${submitted.target_type === 'sku' ? 'SKU' : 'category'} named "${submitted.target}".`
            : `Could not run the forecast. ${error.message}`}
        </p>
      )}
      {!data && loading && <p className="loading">Running forecast…</p>}

      {data && (
        <div className={loading ? 'forecast__body is-stale' : 'forecast__body'}>
          {data.fallback && (
            <p className="card__caveat" role="status">
              {data.fallback.reason}
            </p>
          )}

          <div className="forecast__grid">
            <section className="card">
              <header className="card__header">
                <h3 className="card__title">
                  {data.resolved_target} — observed and forecast
                </h3>
              </header>
              <ForecastChart result={data} />
              <ForecastExplainabilityPanel explain={data.explainability} />
            </section>

            <section className="card">
              <header className="card__header">
                <h3 className="card__title">Recommendation</h3>
              </header>
              <p className="forecast__headline metric">
                {Math.round(data.recommendation.total_recommended)}
                <span className="forecast__unit">units</span>
              </p>
              <p className="forecast__text">{data.recommendation.text}</p>
            </section>
          </div>

          <section className="card">
            <header className="card__header">
              <h3 className="card__title">Forecast detail</h3>
            </header>
            <div className="table-scroll">
              <table className="data-table">
                <thead>
                  <tr>
                    <th scope="col">Month</th>
                    <th scope="col">Forecast</th>
                    <th scope="col">Buffer ({data.recommendation.buffer_pct}%)</th>
                    <th scope="col">Recommended inventory</th>
                  </tr>
                </thead>
                <tbody>
                  {data.forecast.map((point) => (
                    <tr key={point.month}>
                      <td>{point.month.slice(0, 7)}</td>
                      <td className="tabular">{point.forecast_quantity.toFixed(1)}</td>
                      <td className="tabular">{point.buffer_units.toFixed(1)}</td>
                      <td className="tabular">{point.recommended_inventory.toFixed(1)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>

          <section className="card">
            <header className="card__header">
              <h3 className="card__title">Methodology</h3>
            </header>
            <p className="forecast__text">{data.methodology}</p>
          </section>
        </div>
      )}
    </div>
  )
}
