/**
 * Relative phrases like "last month" resolve against the dataset's final
 * order date, not the wall clock — the data ends in 2025 and would otherwise
 * return nothing.
 *
 * TODO(ticket-4): `GET /api/meta` now serves `dataset.anchor` authoritatively.
 * Ticket 4 must consume it and DELETE these constants — keeping both is the
 * two-sources-of-truth problem this project exists to avoid.
 */
export const DATASET_ANCHOR = '2025-12-30'
export const DATASET_START = '2025-01-01'
