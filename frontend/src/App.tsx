import { useEffect, useState } from 'react'
import { getHealth, type HealthResponse } from './lib/api'

type BackendState =
  | { kind: 'loading' }
  | { kind: 'ok'; data: HealthResponse }
  | { kind: 'error'; message: string }

function App() {
  const [backend, setBackend] = useState<BackendState>({ kind: 'loading' })

  useEffect(() => {
    const controller = new AbortController()
    getHealth(controller.signal)
      .then((data) => setBackend({ kind: 'ok', data }))
      .catch((error: unknown) => {
        if (controller.signal.aborted) return
        const message = error instanceof Error ? error.message : 'Unknown error'
        setBackend({ kind: 'error', message })
      })
    return () => controller.abort()
  }, [])

  return (
    <main className="min-h-screen bg-emerald-50 px-4 py-16 text-slate-800">
      <div className="mx-auto max-w-2xl">
        <h1 className="text-4xl font-bold tracking-tight text-emerald-800">
          Food Intelligence
        </h1>
        <p className="mt-3 text-lg text-slate-600">
          Find recipes from the ingredients you have, understand their nutrition,
          and plan your meals.
        </p>

        <section className="mt-10 rounded-xl border border-emerald-200 bg-white p-6 shadow-sm">
          <h2 className="text-sm font-semibold uppercase tracking-wide text-slate-500">
            Backend status
          </h2>
          <BackendStatus state={backend} />
        </section>
      </div>
    </main>
  )
}

function BackendStatus({ state }: { state: BackendState }) {
  if (state.kind === 'loading') {
    return <p className="mt-2 text-slate-500">Checking connection…</p>
  }
  if (state.kind === 'error') {
    return (
      <p className="mt-2 text-red-700" role="alert">
        <span className="mr-2 inline-block h-3 w-3 rounded-full bg-red-500" />
        Cannot reach the API: {state.message}
      </p>
    )
  }
  return (
    <p className="mt-2 text-emerald-800">
      <span className="mr-2 inline-block h-3 w-3 rounded-full bg-emerald-500" />
      Connected to <strong>{state.data.service}</strong> v{state.data.version} (
      {state.data.environment}) — status: {state.data.status}
    </p>
  )
}

export default App
