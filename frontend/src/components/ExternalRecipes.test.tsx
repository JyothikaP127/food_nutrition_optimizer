import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import FindRecipesPage from '../pages/FindRecipesPage'
import { aiRecipes, FILTERS, mealDbSearch, searchResponse } from '../test/fixtures'
import { json, mockApi, type MockHandler } from '../test/mockApi'
import { renderRoutes } from '../test/render'

function setup(handlers: Record<string, MockHandler>) {
  return mockApi({
    '/api/recipes/filters': () => FILTERS,
    '/api/ingredients': () => [],
    '/api/recipes/search': () => searchResponse({ total: 0, results: [], public_recipe_count: 0 }),
    ...handlers,
  })
}

function renderAt(path: string) {
  return renderRoutes([{ path: '/recipes', element: <FindRecipesPage /> }], path)
}

describe('External recipes on Find Recipes', () => {
  it('lists TheMealDB recipes with their origin, matched ingredients and attribution', async () => {
    const api = setup({ '/api/mealdb/search': () => mealDbSearch() })
    renderAt('/recipes?ingredient=chicken&ingredient=garlic')
    const link = await screen.findByRole('link', { name: 'Fixture teriyaki chicken' })
    expect(link).toHaveAttribute('href', '/recipes/themealdb/52772')
    const card = link.closest('article')!
    expect(within(card).getByText('From TheMealDB')).toBeInTheDocument()
    expect(within(card).getByText('Uses 2 of your 2 ingredients')).toBeInTheDocument()
    expect(within(card).getByText('Japanese · Chicken')).toBeInTheDocument()
    // a recipe without an image still renders (placeholder) and without area/category
    expect(screen.getByRole('link', { name: 'Fixture chicken handi' })).toBeInTheDocument()
    expect(screen.getByText(/Recipe data and imagery:/)).toHaveTextContent('Recipe data and imagery: TheMealDB')
    expect(api.callsTo('/api/mealdb/search')[0].searchParams.getAll('ingredient')).toEqual(['chicken', 'garlic'])
  })

  it('offers AI generation only when matches are few, and never calls the AI on its own', async () => {
    const api = setup({ '/api/mealdb/search': () => mealDbSearch({ full_matches: 1 }) })
    const view = renderAt('/recipes?ingredient=chicken&ingredient=garlic')
    expect(await screen.findByRole('button', { name: 'Generate recipes with AI' })).toBeInTheDocument()
    view.unmount()
    renderAt('/recipes?ingredient=chicken&ingredient=garlic') // a "refresh"
    await screen.findByRole('button', { name: 'Generate recipes with AI' })
    expect(api.callsTo('/api/ai/recipes')).toHaveLength(0)
  })

  it('hides the AI action when there are enough close matches', async () => {
    setup({ '/api/mealdb/search': () => mealDbSearch({ full_matches: 3 }) })
    renderAt('/recipes?ingredient=chicken&ingredient=garlic')
    await screen.findByRole('link', { name: 'Fixture teriyaki chicken' })
    expect(screen.queryByRole('button', { name: 'Generate recipes with AI' })).toBeNull()
  })

  it('generates on request and labels the results AI-generated', async () => {
    const api = setup({ '/api/mealdb/search': () => mealDbSearch({ results: [], full_matches: 0 }), '/api/ai/recipes': () => aiRecipes() })
    const user = userEvent.setup()
    renderAt('/recipes?ingredient=chicken&ingredient=garlic')
    expect(await screen.findByText(/TheMealDB has no recipes listed/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Generate recipes with AI' }))
    const title = await screen.findByRole('heading', { name: 'Fixture garlic chicken stir-fry' })
    const card = title.closest('article')!
    expect(within(card).getByText('AI-generated')).toBeInTheDocument()
    expect(screen.getByText('AI-generated suggestions', { selector: 'p' })).toBeInTheDocument() // the notice title
    expect(screen.getByText(/not verified or tested/)).toBeInTheDocument()
    await user.click(within(card).getByText('Show ingredients, steps and nutrition'))
    expect(within(card).getByText('Stir-fry with garlic.')).toBeInTheDocument()
    expect(within(card).getByText('not matched')).toBeInTheDocument()
    expect(within(card).getByText('Estimated nutrition')).toBeInTheDocument()
    const posts = api.requests.filter((r) => r.url.pathname === '/api/ai/recipes')
    expect(posts).toHaveLength(1)
    expect(posts[0].method).toBe('POST')
    expect(posts[0].body).toEqual({ ingredients: ['chicken', 'garlic'], count: 3 })
    expect(screen.getByRole('button', { name: 'Generate new suggestions' })).toBeEnabled()
  })

  it('shows the server explanation when the AI quota is used up, keeping other results usable', async () => {
    setup({
      '/api/mealdb/search': () => mealDbSearch({ full_matches: 0 }),
      '/api/ai/recipes': () => json({ detail: 'The free AI quota is used up for now. Please try again later; existing recipes still work.' }, 503),
    })
    const user = userEvent.setup()
    renderAt('/recipes?ingredient=chicken')
    await user.click(await screen.findByRole('button', { name: 'Generate recipes with AI' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('The free AI quota is used up for now.')
    expect(screen.getByRole('link', { name: 'Fixture teriyaki chicken' })).toBeInTheDocument()
  })

  it('explains a TheMealDB failure with its own retry, and still offers AI', async () => {
    let attempt = 0
    setup({
      '/api/mealdb/search': () => (++attempt === 1 ? json({ detail: 'TheMealDB took too long to answer. Please try again.' }, 503) : mealDbSearch()),
    })
    const user = userEvent.setup()
    renderAt('/recipes?ingredient=chicken')
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('TheMealDB took too long to answer.')
    expect(screen.getByRole('button', { name: 'Generate recipes with AI' })).toBeInTheDocument()
    await user.click(within(alert).getByRole('button', { name: 'Retry TheMealDB search' }))
    await waitFor(() => expect(screen.getByRole('link', { name: 'Fixture teriyaki chicken' })).toBeInTheDocument())
  })
})
