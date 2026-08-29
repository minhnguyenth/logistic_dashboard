interface DataTableProps {
  columns: string[]
  rows: Record<string, unknown>[]
  caption: string
}

function render(value: unknown): string {
  if (value === null || value === undefined) return '—'
  if (typeof value === 'boolean') return value ? 'yes' : 'no'
  return String(value)
}

/** Read-only table. There is no edit affordance anywhere: the dataset is read-only. */
export function DataTable({ columns, rows, caption }: DataTableProps) {
  return (
    <div className="table-scroll">
      <table className="data-table">
        <caption className="visually-hidden">{caption}</caption>
        <thead>
          <tr>
            {columns.map((column) => (
              <th key={column} scope="col">
                {column.replace(/_/g, ' ')}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, index) => (
            <tr key={String(row.order_id ?? index)}>
              {columns.map((column) => (
                <td key={column} className={typeof row[column] === 'number' ? 'tabular' : ''}>
                  {render(row[column])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
