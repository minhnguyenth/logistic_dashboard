interface SelectFilterProps {
  label: string
  value: string
  options: string[]
  onChange: (value: string) => void
  /** Prepend an empty "no filter" option. Off for a required choice whose
   *  own option list already contains the everything case. */
  includeAll?: boolean
  allLabel?: string
  formatOption?: (value: string) => string
}

/** One labelled dropdown, used by both the global and the Data-tab filters. */
export function SelectFilter({
  label,
  value,
  options,
  onChange,
  includeAll = true,
  allLabel = 'All',
  formatOption = (option) => option,
}: SelectFilterProps) {
  return (
    <label className="filter">
      <span className="filter__label">{label}</span>
      <select
        className="filter__control"
        value={value}
        onChange={(event) => onChange(event.target.value)}
      >
        {includeAll && <option value="">{allLabel}</option>}
        {options.map((option) => (
          <option key={option} value={option}>
            {formatOption(option)}
          </option>
        ))}
      </select>
    </label>
  )
}
