// Test helper: replaces global fetch with a small router of mocked API responses.
// Keys are API paths. An exact path matches only itself; a key ending in "*" matches every path that
// starts with the part before the "*" (handlers receive the full URL, so they can branch on it).
import { vi } from 'vitest'

export type MockRequest = { method: string; headers: Headers; body: unknown; credentials?: RequestCredentials }
export type MockHandler = (url: URL, request: MockRequest) => unknown | Response | Promise<unknown | Response>

export function json(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } })
}

export function mockApi(handlers: Record<string, MockHandler>) {
  const calls: URL[] = []
  const requests: (MockRequest & { url: URL })[] = []
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(String(input instanceof Request ? input.url : input), 'http://localhost')
    const request: MockRequest = {
      method: (init?.method ?? 'GET').toUpperCase(),
      headers: new Headers(init?.headers),
      body: typeof init?.body === 'string' ? JSON.parse(init.body) : undefined,
      credentials: init?.credentials,
    }
    calls.push(url)
    requests.push({ url, ...request })
    const entry = Object.entries(handlers).find(([pattern]) =>
      pattern.endsWith('*') ? url.pathname.startsWith(pattern.slice(0, -1)) : url.pathname === pattern,
    )
    if (!entry) return json({ detail: 'Not found' }, 404)
    const result = await entry[1](url, request)
    return result instanceof Response ? result : json(result)
  })
  vi.stubGlobal('fetch', fetchMock)
  return {
    calls,
    /** Every request with its method, headers and parsed JSON body. */
    requests,
    fetchMock,
    /** All calls to a path, as URL objects. */
    callsTo: (path: string) => calls.filter((u) => u.pathname === path),
  }
}
