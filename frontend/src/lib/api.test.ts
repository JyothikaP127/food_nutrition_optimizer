import { describe, expect, it, vi } from 'vitest'
import { json, mockApi } from '../test/mockApi'
import { ApiError, getRecipe, searchRecipes } from './api'

describe('api client', () => {
  it('sends repeated query parameters and omits empty ones', async () => {
    const api = mockApi({ '/api/recipes/search': () => ({ results: [] }) })
    await searchRecipes({ ingredients: ['onion', 'toor dal'], diets: ['vegetarian'], cuisine: undefined, limit: 12, offset: 24 })
    const url = api.callsTo('/api/recipes/search')[0]
    expect(url.searchParams.getAll('ingredient')).toEqual(['onion', 'toor dal'])
    expect(url.searchParams.getAll('diet')).toEqual(['vegetarian'])
    expect(url.searchParams.has('cuisine')).toBe(false)
    expect(url.searchParams.get('offset')).toBe('24')
  })

  it.each([
    [404, 'Not found.'],
    [422, 'Some search values are invalid. Please adjust them and try again.'],
    [429, 'Too many requests in a short time. Please wait a moment and try again.'],
    [503, 'The service is temporarily unavailable. Please try again shortly.'],
  ])('maps HTTP %i to a user-safe message', async (status, message) => {
    mockApi({ '/api/recipes/x': () => json({ detail: 'internal detail' }, status) })
    await expect(getRecipe('x')).rejects.toEqual(new ApiError(status, message))
  })

  it('turns network failures into a friendly error', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new TypeError('Failed to fetch'))))
    const error = await getRecipe('x').catch((e: unknown) => e)
    expect(error).toBeInstanceOf(ApiError)
    expect((error as ApiError).status).toBe(0)
  })

  it('lets aborts through unchanged', async () => {
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new DOMException('aborted', 'AbortError'))))
    await expect(getRecipe('x')).rejects.toMatchObject({ name: 'AbortError' })
  })

  it('encodes slugs in paths', async () => {
    const api = mockApi({ '/api/recipes/a%20b': () => ({}) })
    await getRecipe('a b')
    expect(api.calls[0].pathname).toBe('/api/recipes/a%20b')
  })
})
