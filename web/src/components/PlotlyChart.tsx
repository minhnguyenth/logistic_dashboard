import { Suspense, lazy, useMemo } from 'react'

import type { ForecastResult, QueryResult, ResultRow } from '../api/types'
import { formatValue, readTheme, type ChartTheme } from '../lib/format'

/**
 * Plotly is ~380 kB gzipped — larger than the rest of the app several times
 * over — so it is loaded on demand. The basic bundle covers scatter, bar and
 * pie, which is every chart the backend can ask for.
 */
const Plot = lazy(async () => {
  const [factory, plotly] = await Promise.all([
    import('react-plotly.js/factory'),
    import('plotly.js-basic-dist-min'),
  ])
  return { default: factory.default(plotly.default) }
})

const FONT = { family: 'ui-monospace, "SF Mono", Menlo, monospace', size: 11 }
const CONFIG = { displayModeBar: false, responsive: true }

/** The layout every chart starts from. One definition, so the two callers
 *  cannot drift apart on margins, axes or hover styling. */
function baseLayout(theme: ChartTheme, height: number) {
  return {
    height,
    margin: { l: 52, r: 16, t: 8, b: 40 },
    paper_bgcolor: 'transparent',
    plot_bgcolor: 'transparent',
    font: { ...FONT, color: theme.textSecondary },
    xaxis: {
      automargin: true,
      showgrid: false,
      zeroline: false,
      linecolor: theme.border,
      tickfont: FONT,
    },
    yaxis: {
      automargin: true,
      gridcolor: theme.border,
      zeroline: false,
      linewidth: 0,
      tickfont: FONT,
    },
    showlegend: false,
    hoverlabel: {
      bgcolor: theme.text,
      bordercolor: theme.text,
      font: { ...FONT, color: theme.page },
    },
    bargap: 0.35,
  }
}

/** Suspense boundary plus the lazily loaded Plot, shared by both charts. */
function ChartFrame({
  data,
  layout,
  height,
}: {
  data: unknown
  layout: unknown
  height: number
}) {
  return (
    <Suspense fallback={<div className="chart__loading" style={{ height }} aria-busy="true" />}>
      <Plot
        data={data as never}
        layout={layout as never}
        config={CONFIG}
        style={{ width: '100%', height }}
        useResizeHandler
      />
    </Suspense>
  )
}

/** Fixed slot order, assigned by entity and never cycled. A 9th series folds
 *  into "Other" rather than reusing a hue that already means something. */
const SERIES_COLORS = [
  '#2a78d6',
  '#eb6834',
  '#1baf7a',
  '#eda100',
  '#e87ba4',
  '#008300',
  '#4a3aa7',
  '#e34948',
]
const MAX_SERIES = SERIES_COLORS.length

/** Slot 2 of the categorical order, so a forecast never wears the observed hue. */
const FORECAST_COLOR = SERIES_COLORS[1]

function groupBySeries(rows: ResultRow[]): Map<string, ResultRow[]> {
  const groups = new Map<string, ResultRow[]>()
  for (const row of rows) {
    const existing = groups.get(row.label)
    if (existing) existing.push(row)
    else groups.set(row.label, [row])
  }
  if (groups.size <= MAX_SERIES) return groups

  const ordered = [...groups.entries()]
  const kept = new Map(ordered.slice(0, MAX_SERIES - 1))
  kept.set('Other', ordered.slice(MAX_SERIES - 1).flatMap(([, group]) => group))
  return kept
}

export function PlotlyChart({ result, height = 240 }: { result: QueryResult; height?: number }) {
  const { rows, chart, explainability } = result

  // Read every token once per render rather than once per row.
  const theme = useMemo(() => readTheme(), [])

  const { data, layout } = useMemo(() => {
    const unit = explainability.unit
    const base = baseLayout(theme, height)

    // A rate axis must read as a rate. Left alone Plotly ticks 0, 0.1, 0.2
    // while the direct labels say 28.6%, putting two unit systems on one chart.
    const valueAxis = unit === 'rate' ? { ...base.yaxis, tickformat: '.0%' } : base.yaxis

    if (chart.chart_type === 'line') {
      // A real date axis: Plotly labels by the spacing of the data, so a weekly
      // or daily series is not collapsed into repeated month names.
      const dateAxis = { ...base.xaxis, type: 'date' }

      if (!chart.series) {
        return {
          data: [
            {
              type: 'scatter',
              mode: 'lines+markers',
              x: rows.map((row) => row.bucket),
              y: rows.map((row) => row.value ?? 0),
              line: { width: 2, color: theme.accent },
              marker: { size: 8, color: theme.accent },
              hovertemplate: '%{x|%Y-%m-%d}<br>%{y}<extra></extra>',
            },
          ],
          layout: { ...base, xaxis: dateAxis },
        }
      }

      const groups = [...groupBySeries(rows).entries()]
      return {
        data: groups.map(([name, group], index) => ({
          type: 'scatter',
          mode: 'lines+markers',
          name,
          x: group.map((row) => row.bucket),
          y: group.map((row) => row.value ?? 0),
          line: { width: 2, color: SERIES_COLORS[index % MAX_SERIES] },
          marker: { size: 8, color: SERIES_COLORS[index % MAX_SERIES] },
          hovertemplate: `${name}<br>%{x|%Y-%m-%d}<br>%{y}<extra></extra>`,
        })),
        // Identity is never colour alone: two or more series always get a legend.
        layout: { ...base, xaxis: dateAxis, showlegend: groups.length > 1 },
      }
    }

    const labels = rows.map((row) => row.label)
    const values = rows.map((row) => row.value ?? 0)

    if (chart.chart_type === 'pie') {
      return {
        data: [
          {
            type: 'pie',
            labels,
            values,
            hole: 0.58,
            sort: false,
            direction: 'clockwise',
            textinfo: 'label+value',
            textposition: 'outside',
            // Reserve room for leader lines; without it the smallest slices'
            // labels are clipped by the card edge.
            automargin: true,
            outsidetextfont: { ...FONT, color: theme.textSecondary },
            marker: {
              colors: labels.map((label) => theme.status[label] ?? theme.accent),
              line: { color: theme.surface, width: 2 },
            },
            hovertemplate: '%{label}<br>%{value} orders (%{percent})<extra></extra>',
          },
        ],
        layout: {
          ...base,
          margin: { l: 8, r: 8, t: 8, b: 8 },
          // A legend as well as the labels: a clipped label must never leave a
          // slice identified by colour alone.
          showlegend: true,
          legend: { orientation: 'h', y: -0.08, font: FONT },
        },
      }
    }

    // Bar. Low-confidence groups keep their place but are hatched and carry
    // their sample size, so a small denominator can never pass as a fact.
    const hasSmallGroups = rows.some((row) => row.low_confidence)
    return {
      data: [
        {
          type: 'bar',
          x: labels,
          y: values,
          text: rows.map((row) => formatValue(row.value, unit)),
          textposition: 'outside',
          textfont: { ...FONT, color: theme.textSecondary },
          cliponaxis: false,
          marker: {
            color: rows.map((row) => (row.low_confidence ? theme.textMuted : theme.accent)),
            pattern: hasSmallGroups
              ? {
                  shape: rows.map((row) => (row.low_confidence ? '/' : '')),
                  bgcolor: theme.surface,
                  size: 6,
                  solidity: 0.35,
                }
              : undefined,
          },
          hovertemplate: rows.map((row) =>
            row.sample_size === null
              ? '%{x}<br>%{y}<extra></extra>'
              : `%{x}<br>%{y} (n=${row.sample_size})${row.low_confidence ? ' · low confidence' : ''}<extra></extra>`,
          ),
        },
      ],
      layout: { ...base, yaxis: valueAxis },
    }
  }, [rows, chart.chart_type, chart.series, explainability.unit, height, theme])

  if (rows.length === 0) {
    return <p className="chart__empty">No orders match these filters.</p>
  }

  return <ChartFrame data={data} layout={layout} height={height} />
}


/**
 * Historical demand and its forecast on one axis. Kept in this module so every
 * Plotly layout decision stays in one place, per the wrapper's remit.
 *
 * The forecast trace repeats the final observed month so the two lines meet,
 * and is dashed — a projection should not look like a measurement.
 */
export function ForecastChart({ result, height = 260 }: { result: ForecastResult; height?: number }) {
  const theme = useMemo(() => readTheme(), [])

  const { data, layout } = useMemo(() => {
    const lastObserved = result.history.at(-1)
    const bridge = lastObserved ? [lastObserved] : []

    return {
      data: [
        {
          type: 'scatter',
          mode: 'lines+markers',
          name: 'Observed',
          x: result.history.map((point) => point.month),
          y: result.history.map((point) => point.quantity),
          line: { width: 2, color: theme.accent },
          marker: { size: 7, color: theme.accent },
          hovertemplate: 'Observed<br>%{x|%b %Y}<br>%{y} units<extra></extra>',
        },
        {
          type: 'scatter',
          mode: 'lines+markers',
          name: `Forecast (${result.method})`,
          x: [...bridge.map((p) => p.month), ...result.forecast.map((p) => p.month)],
          y: [
            ...bridge.map((p) => p.quantity),
            ...result.forecast.map((p) => p.forecast_quantity),
          ],
          line: { width: 2, color: FORECAST_COLOR, dash: 'dot' },
          marker: { size: 7, color: FORECAST_COLOR, symbol: 'circle-open' },
          hovertemplate: 'Forecast<br>%{x|%b %Y}<br>%{y:.1f} units<extra></extra>',
        },
      ],
      layout: {
        ...baseLayout(theme, height),
        xaxis: { ...baseLayout(theme, height).xaxis, type: 'date' },
        yaxis: {
          ...baseLayout(theme, height).yaxis,
          // Axis label comes from the response's chart descriptor rather
          // than being hardcoded here.
          title: { text: result.chart.y, font: { ...FONT, size: 10 } },
        },
        showlegend: true,
        legend: { orientation: 'h', y: -0.22, font: FONT },
      },
    }
  }, [result, height, theme])

  return <ChartFrame data={data} layout={layout} height={height} />
}
