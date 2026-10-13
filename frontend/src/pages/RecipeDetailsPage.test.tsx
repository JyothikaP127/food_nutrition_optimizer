import { act, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { recipeDetail, recipeNutrition } from '../test/fixtures'
import { json, mockApi, type MockHandler } from '../test/mockApi'
import { renderRoutes } from '../test/render'
import RecipeDetailsPage from './RecipeDetailsPage'

function recipeApi(details: Record<string, ReturnType<typeof recipeDetail> | null>): Record<string, MockHandler> {
  return {
    '/api/recipes/*': (url) => {
      const [, , , slug, sub] = url.pathname.split('/')
      const recipe = details[slug]
      if (!recipe) return json({ detail: 'Recipe not found' }, 404)
      if (sub === 'nutrition') {
        const servings = Number(url.searchParams.get('servings') ?? recipe.servings)
        return recipeNutrition(slug, servings, { recipe_servings: recipe.servings })
      }
      return recipe
    },
  }
}

function renderAt(path: string) {
  return renderRoutes([{ path: '/recipes/:recipeId', element: <RecipeDetailsPage /> }], path)
}

describe('Recipe Details', () => {
  it('shows a loading state, then the recipe with source attribution', async () => {
    mockApi(recipeApi({ a: recipeDetail('a') }))
    renderAt('/recipes/a')
    expect(screen.getByRole('status')).toHaveTextContent('Loading recipe')
    expect(await screen.findByRole('heading', { level: 1, name: 'Fixture recipe a' })).toBeInTheDocument()
    expect(screen.getByText('Fixture attribution')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View the original recipe' })).toHaveAttribute('href', 'https://example.org/fixture')
    expect(screen.getByRole('link', { name: 'Fixture licence' })).toHaveAttribute('href', 'https://example.org/licence')  // licence notice
    expect(screen.getByText('not matched')).toBeInTheDocument()  // the unrecognised ingredient line is flagged
  })

  it('treats missing or unpublished recipes as not found', async () => {
    mockApi(recipeApi({}))
    renderAt('/recipes/unpublished')
    expect(await screen.findByRole('heading', { level: 1, name: 'Recipe not found' })).toBeInTheDocument()
  })

  it('labels partial and estimated nutrition instead of showing it as complete', async () => {
    mockApi(recipeApi({ a: recipeDetail('a') }))
    renderAt('/recipes/a')
    expect(await screen.findByText('Per serving (recipe made for 4)')).toBeInTheDocument()
    expect(screen.getAllByText('Partial · 50% of ingredients').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Estimated').length).toBeGreaterThan(0)
    expect(screen.getAllByText('Not available').length).toBeGreaterThan(0)  // missing values are never shown as 0
  })

  it('recalculates nutrition when the serving count changes', async () => {
    const api = mockApi(recipeApi({ a: recipeDetail('a') }))
    const user = userEvent.setup()
    renderAt('/recipes/a')
    await screen.findByText('Per serving (recipe made for 4)')
    await user.click(screen.getByRole('button', { name: 'Increase servings' }))
    expect(await screen.findByText('Per serving (recipe made for 5)')).toBeInTheDocument()
    const servings = api.calls.filter((u) => u.pathname.endsWith('/nutrition')).map((u) => u.searchParams.get('servings'))
    expect(servings).toEqual(['4', '5'])
  })

  it('resets the serving count when navigating directly to another recipe', async () => {
    mockApi(recipeApi({ a: recipeDetail('a'), b: recipeDetail('b', { servings: 2 }) }))
    const user = userEvent.setup()
    const { router } = renderAt('/recipes/a')
    await screen.findByText('Per serving (recipe made for 4)')
    await user.click(screen.getByRole('button', { name: 'Increase servings' }))
    await screen.findByText('Per serving (recipe made for 5)')
    await act(() => router.navigate('/recipes/b'))
    expect(await screen.findByRole('heading', { level: 1, name: 'Fixture recipe b' })).toBeInTheDocument()
    expect(await screen.findByText('Per serving (recipe made for 2)')).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Servings' })).toHaveTextContent('2')
  })

  it('shows one undivided instruction paragraph without a misleading step number', async () => {
    mockApi(recipeApi({ a: recipeDetail('a', { instructions: ['Fixture paragraph. Second sentence.'] }) }))
    renderAt('/recipes/a')
    const paragraph = await screen.findByText('Fixture paragraph. Second sentence.')
    expect(paragraph.tagName).toBe('P')
    expect(paragraph.closest('ol')).toBeNull()
  })

  it('marks portion-based and volume-scaled grams as estimated, but not exact mass', async () => {
    mockApi({
      '/api/recipes/*': (url) =>
        url.pathname.endsWith('/nutrition')
          ? recipeNutrition('a', 4, {
              lines: [
                { position: 1, text: '200 g Fixture flour', grams: 200, grams_method: 'mass_unit', basis: 'mass unit (exact)', food: 'Fixture food', status: 'ok' },
                { position: 2, text: '2 tsp Fixture juice', grams: 10.2, grams_method: 'fdc_portion_scaled', basis: 'scaled', food: 'Fixture food', status: 'ok' },
              ],
            })
          : recipeDetail('a'),
    })
    renderAt('/recipes/a')
    expect(await screen.findByText(/Counted · 200 g · USDA/)).toBeInTheDocument()
    expect(screen.getByText(/10\.2 g \(estimated\)/)).toBeInTheDocument()
  })

  it('reports a failing nutrition request without hiding the recipe', async () => {
    mockApi({
      '/api/recipes/*': (url) => (url.pathname.endsWith('/nutrition') ? json({ detail: 'x' }, 500) : recipeDetail('a')),
    })
    renderAt('/recipes/a')
    await screen.findByRole('heading', { level: 1, name: 'Fixture recipe a' })
    await waitFor(() => expect(screen.getByRole('alert')).toHaveTextContent('temporarily unavailable'))
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
  })
})
