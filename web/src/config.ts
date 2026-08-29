/**
 * Relative phrases like "last month" resolve against the dataset's final
 * order date, not the wall clock — the data ends in 2025 and would otherwise
 * return nothing.
 *
 * TODO(ticket-3): read this from `GET /api/meta` so the anchor has exactly one
 * definition. It is a placeholder here only because Ticket 1 has no database.
 */
export const DATASET_ANCHOR = '2025-12-30'
export const DATASET_START = '2025-01-01'
