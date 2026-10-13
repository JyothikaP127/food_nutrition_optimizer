import { act, renderHook, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ApiError } from './api'
import { useApi } from './useApi'

function deferred<T>() {
  let resolve!: (v: T) => void
  let reject!: (e: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

describe('useApi', () => {
  it('stays idle and sends nothing when the key is null', () => {
    const request = vi.fn()
    const { result } = renderHook(() => useApi(null, request))
    expect(result.current.state.status).toBe('idle')
    expect(request).not.toHaveBeenCalled()
  })

  it('goes from loading to success', async () => {
    const d = deferred<string>()
    const { result } = renderHook(() => useApi('k', () => d.promise))
    expect(result.current.state.status).toBe('loading')
    await act(async () => d.resolve('done'))
    expect(result.current.state).toEqual({ status: 'success', data: 'done' })
  })

  it('reports errors with a user-safe message and the HTTP status', async () => {
    const { result } = renderHook(() => useApi('k', () => Promise.reject(new ApiError(404, 'Not found.'))))
    await waitFor(() => expect(result.current.state.status).toBe('error'))
    expect(result.current.state).toEqual({ status: 'error', message: 'Not found.', httpStatus: 404 })
  })

  it('retries with reload() and shows loading again', async () => {
    let attempt = 0
    const request = vi.fn(() => (++attempt === 1 ? Promise.reject(new Error('boom')) : Promise.resolve('ok')))
    const { result } = renderHook(() => useApi('k', request))
    await waitFor(() => expect(result.current.state.status).toBe('error'))
    act(() => result.current.reload())
    expect(result.current.state.status).toBe('loading')
    await waitFor(() => expect(result.current.state).toEqual({ status: 'success', data: 'ok' }))
    expect(request).toHaveBeenCalledTimes(2)
  })

  it('aborts the previous request when the key changes and ignores its late answer', async () => {
    const first = deferred<string>()
    const second = deferred<string>()
    const signals: AbortSignal[] = []
    const { result, rerender } = renderHook(({ k }) => useApi(k, (signal) => {
      signals.push(signal)
      return k === 'a' ? first.promise : second.promise
    }), { initialProps: { k: 'a' } })
    rerender({ k: 'b' })
    expect(signals[0].aborted).toBe(true)
    await act(async () => second.resolve('from b'))
    await act(async () => first.resolve('stale a'))
    expect(result.current.state).toEqual({ status: 'success', data: 'from b' })
  })

  it('aborts on unmount', () => {
    const signals: AbortSignal[] = []
    const { unmount } = renderHook(() => useApi('k', (signal) => {
      signals.push(signal)
      return new Promise(() => {})
    }))
    unmount()
    expect(signals[0].aborted).toBe(true)
  })
})
