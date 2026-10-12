import { useEffect, useState } from 'react'
import { getHealth } from '../../lib/api'
import { Spinner } from '../ui/States'

type Status = 'loading' | 'online' | 'offline'

/** Small live indicator of the backend health endpoint, with a retry button. */
export function ApiStatus() {
  const [status, setStatus] = useState<Status>('loading')
  const [attempt, setAttempt] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    getHealth(controller.signal)
      .then(() => setStatus('online'))
      .catch(() => {
        if (!controller.signal.aborted) setStatus('offline')
      })
    return () => controller.abort()
  }, [attempt])

  function check() {
    setStatus('loading')
    setAttempt((n) => n + 1)
  }

  return (
    <p className="inline-flex items-center gap-2 text-sm text-herb-100" aria-live="polite">
      {status === 'loading' && (
        <>
          <Spinner className="h-3.5 w-3.5" />
          Checking service status…
        </>
      )}
      {status === 'online' && (
        <>
          <span className="h-2.5 w-2.5 rounded-full bg-herb-300" aria-hidden="true" />
          All services online
        </>
      )}
      {status === 'offline' && (
        <>
          <span className="h-2.5 w-2.5 rounded-full bg-paprika-400" aria-hidden="true" />
          Service unavailable
          <button
            type="button"
            onClick={() => check()}
            className="font-semibold text-white underline underline-offset-2 hover:text-saffron-200"
          >
            Retry
          </button>
        </>
      )}
    </p>
  )
}
