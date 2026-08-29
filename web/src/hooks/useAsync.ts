import { useEffect, useState } from 'react'

export interface AsyncState<T> {
  data: T | null
  error: Error | null
  loading: boolean
}

interface Loaded<T> {
  data: T | null
  error: Error | null
  key: string | null
}

/**
 * Load data and keep the last successful value while a new request is in
 * flight, so changing a filter never blanks the dashboard. Stale responses are
 * discarded rather than overwriting a newer one.
 *
 * Re-runs are keyed by a caller-supplied string, which keeps the effect's
 * dependency list a literal and makes the re-fetch trigger explicit at each
 * call site. `loading` is derived by comparing the requested key with the one
 * that last resolved, so no state is set synchronously inside the effect.
 */
export function useAsync<T>(load: () => Promise<T>, key: string): AsyncState<T> {
  const [loaded, setLoaded] = useState<Loaded<T>>({ data: null, error: null, key: null })

  useEffect(() => {
    let current = true

    load()
      .then((data) => {
        if (current) setLoaded({ data, error: null, key })
      })
      .catch((error: Error) => {
        if (current) setLoaded((previous) => ({ ...previous, error, key }))
      })

    return () => {
      current = false
    }
    // oxlint-disable-next-line react-hooks/exhaustive-deps
  }, [key])

  return { data: loaded.data, error: loaded.error, loading: loaded.key !== key }
}
