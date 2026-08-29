import type { DashboardFilters, MetaResponse } from '../../api/types'
import { SelectFilter } from '../../components/SelectFilter'
import { titleCase } from '../../lib/format'

interface FilterBarProps {
  meta: MetaResponse
  filters: DashboardFilters
  onChange: (changes: Partial<DashboardFilters>) => void
}

const DEFAULTS: DashboardFilters = {
  window: 'all_time',
  date_from: '',
  date_to: '',
  region: [],
  carrier: [],
}

/**
 * Date, region and carrier only. `status` is deliberately absent: it is the
 * measure the delivery KPIs are built from, so filtering by it would zero the
 * delayed count and flatten the delay-rate chart. It lives on the Data tab,
 * where filtering raw rows by status is genuinely useful.
 */
export function FilterBar({ meta, filters, onChange }: FilterBarProps) {
  const hasExplicitDates = Boolean(filters.date_from || filters.date_to)
  const isDefault =
    filters.window === 'all_time' &&
    !hasExplicitDates &&
    filters.region.length === 0 &&
    filters.carrier.length === 0

  return (
    <div className="filter-bar">
      <SelectFilter
        label="Period"
        value={filters.window}
        options={meta.relative_windows}
        includeAll={false}
        formatOption={titleCase}
        onChange={(window) => onChange({ window })}
      />

      <label className="filter">
        <span className="filter__label">From</span>
        <input
          className="filter__control"
          type="date"
          value={filters.date_from}
          min={meta.dataset.first_order_date}
          max={filters.date_to || meta.dataset.last_order_date}
          onChange={(event) => onChange({ date_from: event.target.value })}
        />
      </label>

      <label className="filter">
        <span className="filter__label">To</span>
        <input
          className="filter__control"
          type="date"
          value={filters.date_to}
          min={filters.date_from || meta.dataset.first_order_date}
          max={meta.dataset.last_order_date}
          onChange={(event) => onChange({ date_to: event.target.value })}
        />
      </label>

      <SelectFilter
        label="Region"
        value={filters.region[0] ?? ''}
        options={meta.filter_values.region ?? []}
        onChange={(region) => onChange({ region: region ? [region] : [] })}
      />
      <SelectFilter
        label="Carrier"
        value={filters.carrier[0] ?? ''}
        options={meta.filter_values.carrier ?? []}
        onChange={(carrier) => onChange({ carrier: carrier ? [carrier] : [] })}
      />

      <button
        type="button"
        className="filter__reset"
        disabled={isDefault}
        onClick={() => onChange(DEFAULTS)}
      >
        Reset
      </button>

      {hasExplicitDates && (
        <p className="filter__note">
          Explicit dates override the period preset.
        </p>
      )}
    </div>
  )
}
