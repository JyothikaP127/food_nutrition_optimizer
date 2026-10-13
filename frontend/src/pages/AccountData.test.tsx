// Favorites, the recipe-page favorite button and the meal planner, against mocked API responses.
import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { PlanEntry, SavedRecipe } from '../lib/api'
import { dateKey, weekDays } from '../lib/week'
import { recipeDetail, recipeNutrition } from '../test/fixtures'
import { json, mockApi } from '../test/mockApi'
import { renderRoutes } from '../test/render'
import FavoritesPage from './FavoritesPage'
import MealPlannerPage from './MealPlannerPage'
import RecipeDetailsPage from './RecipeDetailsPage'

const ME = { email: 'cook@example.org', csrf_token: 'csrf-123' }
const SIGNED_OUT = () => json({ detail: 'Please sign in to continue.' }, 401)
const saved = (slug: string, title: string): SavedRecipe => ({
  slug, title, cuisine: 'Fixture cuisine', course: 'Fixture course', total_minutes: 30, servings: 4, saved_at: '2026-10-14T10:00:00Z',
})
const noContent = () => new Response(null, { status: 204 })

describe('Favorites page', () => {
  it('asks signed-out visitors to sign in and never requests favorites', async () => {
    const api = mockApi({ '/api/auth/me': SIGNED_OUT })
    renderRoutes([{ path: '/favorites', element: <FavoritesPage /> }], '/favorites')
    expect(await screen.findByRole('heading', { name: 'Sign in to see your favorites' })).toBeInTheDocument()
    expect(api.callsTo('/api/me/favorites')).toHaveLength(0)
  })

  it('shows an empty state for a new account', async () => {
    mockApi({ '/api/auth/me': () => ME, '/api/me/favorites': () => [] })
    renderRoutes([{ path: '/favorites', element: <FavoritesPage /> }], '/favorites')
    expect(await screen.findByRole('heading', { name: 'No saved recipes yet' })).toBeInTheDocument()
  })

  it('lists favorites and removes one with the CSRF token', async () => {
    const api = mockApi({
      '/api/auth/me': () => ME,
      '/api/me/favorites': () => [saved('fixture-a', 'Fixture recipe A'), saved('fixture-b', 'Fixture recipe B')],
      '/api/me/favorites/*': noContent,
    })
    const user = userEvent.setup()
    renderRoutes([{ path: '/favorites', element: <FavoritesPage /> }], '/favorites')
    expect(await screen.findByRole('link', { name: 'Fixture recipe A' })).toHaveAttribute('href', '/recipes/fixture-a')
    await user.click(screen.getByRole('button', { name: 'Remove Fixture recipe A from favorites' }))
    await waitFor(() => expect(screen.queryByRole('link', { name: 'Fixture recipe A' })).not.toBeInTheDocument())
    expect(screen.getByRole('link', { name: 'Fixture recipe B' })).toBeInTheDocument()
    expect(screen.getAllByText('Removed "Fixture recipe A" from your favorites.').length).toBeGreaterThan(0)
    const removal = api.requests.find((r) => r.method === 'DELETE')!
    expect(removal.url.pathname).toBe('/api/me/favorites/fixture-a')
    expect(removal.headers.get('X-CSRF-Token')).toBe('csrf-123')
  })

  it('reports a failed load and retries', async () => {
    let calls = 0
    mockApi({ '/api/auth/me': () => ME, '/api/me/favorites': () => (++calls === 1 ? json({ detail: 'x' }, 503) : []) })
    const user = userEvent.setup()
    renderRoutes([{ path: '/favorites', element: <FavoritesPage /> }], '/favorites')
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load your favorites")
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('heading', { name: 'No saved recipes yet' })).toBeInTheDocument()
  })

  it('treats an expired session as signed out', async () => {
    mockApi({ '/api/auth/me': () => ME, '/api/me/favorites': SIGNED_OUT })
    renderRoutes([{ path: '/favorites', element: <FavoritesPage /> }], '/favorites')
    expect(await screen.findByRole('heading', { name: 'Sign in to see your favorites' })).toBeInTheDocument()
  })
})

describe('Favorite button on a recipe', () => {
  function recipeRoutes() {
    return [{ path: '/recipes/:recipeId', element: <RecipeDetailsPage /> }]
  }

  it('offers sign-in to signed-out visitors', async () => {
    mockApi({
      '/api/auth/me': SIGNED_OUT,
      '/api/recipes/*': (url) => (url.pathname.endsWith('/nutrition') ? recipeNutrition('a', 4) : recipeDetail('a')),
    })
    renderRoutes(recipeRoutes(), '/recipes/a')
    expect(await screen.findByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/sign-in?next=%2Frecipes%2Fa')
  })

  it('saves and unsaves the recipe', async () => {
    const api = mockApi({
      '/api/auth/me': () => ME,
      '/api/me/favorites': () => [],
      '/api/me/favorites/*': noContent,
      '/api/recipes/*': (url) => (url.pathname.endsWith('/nutrition') ? recipeNutrition('a', 4) : recipeDetail('a')),
    })
    const user = userEvent.setup()
    renderRoutes(recipeRoutes(), '/recipes/a')
    await user.click(await screen.findByRole('button', { name: 'Save to favorites' }))
    expect(await screen.findByRole('button', { name: 'Saved to favorites' })).toHaveAttribute('aria-pressed', 'true')
    await user.click(screen.getByRole('button', { name: 'Saved to favorites' }))
    expect(await screen.findByRole('button', { name: 'Save to favorites' })).toHaveAttribute('aria-pressed', 'false')
    expect(api.requests.filter((r) => r.url.pathname === '/api/me/favorites/a').map((r) => r.method)).toEqual(['PUT', 'DELETE'])
  })

  it('reports that a recipe can no longer be saved', async () => {
    mockApi({
      '/api/auth/me': () => ME,
      '/api/me/favorites': () => [],
      '/api/me/favorites/*': () => json({ detail: 'Recipe not found' }, 404),
      '/api/recipes/*': (url) => (url.pathname.endsWith('/nutrition') ? recipeNutrition('a', 4) : recipeDetail('a')),
    })
    const user = userEvent.setup()
    renderRoutes(recipeRoutes(), '/recipes/a')
    await user.click(await screen.findByRole('button', { name: 'Save to favorites' }))
    expect(await screen.findByText('Not found.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Save to favorites' })).toBeInTheDocument()
  })
})

describe('Meal planner', () => {
  const days = weekDays(new Date(), 0)
  const monday = dateKey(days[0])
  const mondayLabel = new Intl.DateTimeFormat(undefined, { weekday: 'long' }).format(days[0])
  const entry = (overrides: Partial<PlanEntry>): PlanEntry => ({
    date: monday, slot: 'lunch', note: null, servings: null, recipe: null, recipe_unavailable: false, ...overrides,
  })

  it('works in memory for signed-out visitors and invites them to sign in', async () => {
    const api = mockApi({ '/api/auth/me': SIGNED_OUT })
    const user = userEvent.setup()
    renderRoutes([{ path: '/meal-planner', element: <MealPlannerPage /> }], '/meal-planner')
    expect(await screen.findByText('Sign in to save your plan')).toBeInTheDocument()
    await user.click(screen.getAllByRole('button', { name: new RegExp(`^Add lunch for ${mondayLabel}`) })[0])
    await user.type(screen.getByRole('textbox'), 'Lemon rice')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(screen.getByText('Lemon rice')).toBeInTheDocument()
    expect(api.requests.some((r) => r.url.pathname.startsWith('/api/me/'))).toBe(false)
  })

  it('loads the signed-in week with recipes, and never shows an unavailable recipe', async () => {
    const api = mockApi({
      '/api/auth/me': () => ME,
      '/api/me/favorites': () => [],
      '/api/me/meal-plan': () => [
        entry({ slot: 'lunch', recipe: { slug: 'fixture-a', title: 'Fixture recipe A', servings: 4 }, servings: 2 }),
        entry({ slot: 'dinner', note: 'Leftovers', recipe_unavailable: true }),
      ],
    })
    renderRoutes([{ path: '/meal-planner', element: <MealPlannerPage /> }], '/meal-planner')
    expect(await screen.findByRole('link', { name: 'Fixture recipe A' })).toHaveAttribute('href', '/recipes/fixture-a')
    expect(screen.getByText('· 2 servings')).toBeInTheDocument()
    expect(screen.getByText('This recipe is no longer available.')).toBeInTheDocument()
    const load = api.callsTo('/api/me/meal-plan')[0]
    expect(load.searchParams.get('start')).toBe(monday)
    expect(load.searchParams.get('end')).toBe(dateKey(days[6]))
  })

  it('saves a planned recipe from favorites with servings and the CSRF token', async () => {
    const api = mockApi({
      '/api/auth/me': () => ME,
      '/api/me/favorites': () => [saved('fixture-a', 'Fixture recipe A')],
      '/api/me/meal-plan': () => [],
      '/api/me/meal-plan/*': (_url, request) =>
        entry({ slot: 'lunch', note: null, servings: 3, recipe: { slug: 'fixture-a', title: 'Fixture recipe A', servings: 4 }, ...(request.body as object) }),
    })
    const user = userEvent.setup()
    renderRoutes([{ path: '/meal-planner', element: <MealPlannerPage /> }], '/meal-planner')
    await user.click(await screen.findByRole('button', { name: new RegExp(`^Add lunch for ${mondayLabel}`) }))
    await user.selectOptions(await screen.findByRole('combobox', { name: /Saved recipe for lunch/ }), 'fixture-a')
    await user.type(screen.getByRole('spinbutton', { name: 'Servings' }), '3')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('link', { name: 'Fixture recipe A' })).toBeInTheDocument()
    const put = api.requests.find((r) => r.method === 'PUT')!
    expect(put.url.pathname).toBe(`/api/me/meal-plan/${monday}/lunch`)
    expect(put.headers.get('X-CSRF-Token')).toBe('csrf-123')
    expect(put.body).toEqual({ note: null, recipe_slug: 'fixture-a', servings: 3 })
  })

  it('shows save errors without losing the plan, and clears a week on the server', async () => {
    const api = mockApi({
      '/api/auth/me': () => ME,
      '/api/me/favorites': () => [],
      '/api/me/meal-plan': (_url, request) => (request.method === 'DELETE' ? noContent() : [entry({ note: 'Dal' })]),
      '/api/me/meal-plan/*': () => json({ detail: 'Enter a meal or choose a recipe' }, 422),
    })
    const user = userEvent.setup()
    renderRoutes([{ path: '/meal-planner', element: <MealPlannerPage /> }], '/meal-planner')
    const lunch = (await screen.findByText('Dal')).closest('div')!
    await user.click(within(lunch).getByRole('button', { name: /^Edit lunch/ }))
    await user.click(screen.getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Enter a meal or choose a recipe')
    await user.click(screen.getByRole('button', { name: 'Cancel' }))
    expect(screen.getByText('Dal')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /Clear week/ }))
    await waitFor(() => expect(screen.queryByText('Dal')).not.toBeInTheDocument())
    const clear = api.requests.find((r) => r.method === 'DELETE')!
    expect(clear.url.searchParams.get('start')).toBe(monday)
    expect(clear.headers.get('X-CSRF-Token')).toBe('csrf-123')
  })

  it('reports a failed load and retries', async () => {
    let calls = 0
    mockApi({
      '/api/auth/me': () => ME,
      '/api/me/favorites': () => [],
      '/api/me/meal-plan': () => (++calls === 1 ? json({ detail: 'x' }, 503) : []),
    })
    const user = userEvent.setup()
    renderRoutes([{ path: '/meal-planner', element: <MealPlannerPage /> }], '/meal-planner')
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't load your meal plan")
    await user.click(screen.getByRole('button', { name: 'Try again' }))
    expect(await screen.findByText('0')).toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })
})
