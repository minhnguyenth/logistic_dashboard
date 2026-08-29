import { useCallback, useEffect, useState } from 'react'

function read(): URLSearchParams {
  return new URLSearchParams(window.location.search)
}

/**
 * Keep view state in the URL so a filtered dashboard can be shared or reloaded.
 * A reviewer can be handed a link that reproduces exactly what was on screen.
 */
export function useUrlState() {
  const [params, setParams] = useState<URLSearchParams>(read)

  useEffect(() => {
    const onPop = () => setParams(read())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const update = useCallback((changes: Record<string, string | string[] | null>) => {
    const next = read()
    for (const [key, value] of Object.entries(changes)) {
      next.delete(key)
      if (Array.isArray(value)) value.forEach((v) => next.append(key, v))
      else if (value !== null && value !== '') next.set(key, value)
    }
    const search = next.toString()
    window.history.replaceState(null, '', search ? `?${search}` : window.location.pathname)
    setParams(next)
  }, [])

  return { params, update }
}
