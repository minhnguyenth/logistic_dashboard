import type { Unit } from '../api/types'

function token(styles: CSSStyleDeclaration | null, name: string, fallback: string): string {
  return styles?.getPropertyValue(name).trim() || fallback
}

export interface ChartTheme {
  accent: string
  text: string
  textSecondary: string
  textMuted: string
  border: string
  surface: string
  page: string
  status: Record<string, string>
}

/**
 * Read every chart token in one pass. `getComputedStyle` is not free, and the
 * previous per-row call meant one style resolution per data point.
 */
export function readTheme(): ChartTheme {
  const styles =
    typeof window === 'undefined' ? null : getComputedStyle(document.documentElement)
  return {
    accent: token(styles, '--color-accent', '#007694'),
    text: token(styles, '--color-text', '#2b2f36'),
    textSecondary: token(styles, '--color-text-secondary', '#666e78'),
    textMuted: token(styles, '--color-text-muted', '#8a919b'),
    border: token(styles, '--color-border', '#e2e6eb'),
    surface: token(styles, '--color-surface', '#ffffff'),
    page: token(styles, '--color-page', '#f8fafc'),
    status: {
      delivered: token(styles, '--color-delivered', '#0ca30c'),
      delayed: token(styles, '--color-delayed', '#fab219'),
      in_transit: token(styles, '--color-transit', '#3080bc'),
      exception: token(styles, '--color-exception', '#ec835a'),
      canceled: token(styles, '--color-canceled', '#7d8792'),
    },
  }
}

export function statusColor(label: string): string {
  return readTheme().status[label] ?? readTheme().accent
}

export function formatValue(value: number | null, unit: Unit): string {
  if (value === null || Number.isNaN(value)) return '—'
  switch (unit) {
    case 'rate':
      return `${(value * 100).toFixed(1)}%`
    case 'days':
      return `${value.toFixed(2)}d`
    case 'currency':
      return `$${Math.round(value).toLocaleString()}`
    default:
      return Math.round(value).toLocaleString()
  }
}

export function formatDate(iso: string | null): string {
  return iso ? iso.slice(0, 10) : '—'
}

export function titleCase(value: string): string {
  return value.replace(/_/g, ' ').replace(/^./, (c) => c.toUpperCase())
}
