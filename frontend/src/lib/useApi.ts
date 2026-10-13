import { useEffect, useState } from 'react'
import { ApiError, isAbortError } from './api'

export type ApiState<T> =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'success'; data: T }
  | { status: 'error'; message: string; httpStatus: number | null }

/**
 * Run an API request whenever `key` changes (null = don't run). Cancels stale requests,
 * so a slow earlier response never overwrites a newer one. `reload()` repeats the request.
 */
export function useApi<T>(key: string | null, request: (signal: AbortSignal) => Promise<T>) {
  const [state, setState] = useState<{ key: string | null; value: ApiState<T> }>({ key: null, value: { status: 'idle' } })
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    if (key === null) return
    const controller = new AbortController()
    request(controller.signal)
      .then((data) => {
        // A superseded request that still resolves must not overwrite the newer result.
        if (controller.signal.aborted) return
        setState({ key, value: { status: 'success', data } })
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted || isAbortError(error)) return
        const message = error instanceof Error ? error.message : 'Something went wrong.'
        const httpStatus = error instanceof ApiError ? error.status : null
        setState({ key, value: { status: 'error', message, httpStatus } })
      })
    return () => controller.abort()
    // `request` is intentionally not a dependency: callers pass inline functions, and `key` fully
    // describes the request, so a new key (or `reload`) is what triggers a new fetch.
    // oxlint honours eslint-disable comments for its react-hooks rules:
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, attempt])

  const current: ApiState<T> = key === null ? { status: 'idle' } : state.key === key ? state.value : { status: 'loading' }
  function reload() {
    setState((s) => ({ ...s, key: null })) // show the loading state again
    setAttempt((n) => n + 1)
  }
  return { state: current, reload }
}
