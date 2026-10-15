import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { FILTERS, mealDbSearch, recipeSummary, searchResponse } from '../test/fixtures'
import { json, mockApi } from '../test/mockApi'
import { renderRoutes } from '../test/render'
import FindRecipesPage from './FindRecipesPage'

const PAGE_SIZE = 12

function renderAt(path: string) {
  return renderRoutes([{ path: '/recipes', element: <FindRecipesPage /> }], path)
}

describe('Find Recipes', () => {
  it('asks for ingredients before searching', async () => {
    const api = mockApi({ '/api/recipes/filters': () => FILTERS, '/api/ingredients': () => [] })
    renderAt('/recipes')
    expect(await screen.findByRole('heading', { name: 'Start with your ingredients' })).toBeInTheDocument()
    expect(api.callsTo('/api/recipes/search')).toHaveLength(0)
  })

  it('shows ranked results with have/missing ingredients, staples and unknown terms', async () => {
    mockApi({
      '/api/recipes/filters': () => FILTERS,
      '/api/ingredients': () => [],
      '/api/recipes/search': () => searchResponse({ unrecognized_terms: ['xyzzy'] }),
    })
    renderAt('/recipes?ingredient=onion&ingredient=xyzzy')
    const card = (await screen.findByRole('link', { name: 'Fixture tomato rice' })).closest('article')!
    expect(within(card).getByText('You have 1 of 2 recognised ingredients')).toBeInTheDocument()
    expect(within(card).getByText('tomato')).toBeInTheDocument()
    expect(within(card).getByText('Assumed in your pantry: salt, water')).toBeInTheDocument()
    expect(within(card).getByText("2 more ingredients couldn't be compared.")).toBeInTheDocument()
    expect(screen.getByText(/We couldn't match/)).toHaveTextContent('xyzzy')
  })

  it('explains that no recipes are published yet', async () => {
    mockApi({
      '/api/recipes/filters': () => ({ cuisines: [], courses: [], diets: [] }),
      '/api/ingredients': () => [],
      '/api/recipes/search': () => searchResponse({ total: 0, results: [], public_recipe_count: 0 }),
      '/api/mealdb/search': () => mealDbSearch({ results: [] }),
    })
    renderAt('/recipes?ingredient=onion')
    expect(await screen.findByText('Our own recipe collection is being expanded')).toBeInTheDocument()
    expect(screen.getByText(/Existing recipes from TheMealDB are shown below/)).toBeInTheDocument()
    expect(screen.getByText('Cuisine and diet filters appear once published recipes are available.')).toBeInTheDocument()
  })

  it('distinguishes "no matches" from "nothing published"', async () => {
    mockApi({
      '/api/recipes/filters': () => FILTERS,
      '/api/ingredients': () => [],
      '/api/recipes/search': () => searchResponse({ total: 0, results: [] }),
    })
    renderAt('/recipes?ingredient=onion')
    expect(await screen.findByRole('heading', { name: 'No matching recipes' })).toBeInTheDocument()
  })

  it('shows an error with a working retry', async () => {
    let attempt = 0
    mockApi({
      '/api/recipes/filters': () => FILTERS,
      '/api/ingredients': () => [],
      '/api/recipes/search': () => (++attempt === 1 ? json({ detail: 'x' }, 500) : searchResponse()),
      '/api/mealdb/search': () => mealDbSearch({ results: [] }),
    })
    const user = userEvent.setup()
    renderAt('/recipes?ingredient=onion')
    const alert = await screen.findByRole('alert')
    expect(alert).toHaveTextContent('temporarily unavailable')
    await user.click(within(alert).getByRole('button', { name: 'Try again' }))
    expect(await screen.findByRole('link', { name: 'Fixture tomato rice' })).toBeInTheDocument()
  })

  it('submits typed ingredients and filters through the URL', async () => {
    const api = mockApi({
      '/api/recipes/filters': () => FILTERS,
      '/api/ingredients': () => [],
      '/api/recipes/search': () => searchResponse(),
    })
    const user = userEvent.setup()
    const { router } = renderAt('/recipes')
    await user.type(screen.getByRole('combobox', { name: 'Ingredients you have' }), 'onion')
    await user.selectOptions(await screen.findByLabelText('Cuisine'), 'South Indian')
    await user.click(screen.getByRole('checkbox', { name: 'Vegetarian' }))
    await user.click(screen.getByRole('button', { name: 'Find recipes' }))
    await waitFor(() => expect(api.callsTo('/api/recipes/search')).toHaveLength(1))
    const url = api.callsTo('/api/recipes/search')[0]
    expect(url.searchParams.getAll('ingredient')).toEqual(['onion'])
    expect(url.searchParams.get('cuisine')).toBe('South Indian')
    expect(url.searchParams.getAll('diet')).toEqual(['vegetarian'])
    expect(router.state.location.search).toBe('?ingredient=onion&cuisine=South+Indian&diet=vegetarian')
  })

  it('keeps the page in the URL so back/forward move between pages', async () => {
    const api = mockApi({
      '/api/recipes/filters': () => FILTERS,
      '/api/ingredients': () => [],
      '/api/recipes/search': (url) => {
        const offset = Number(url.searchParams.get('offset'))
        return searchResponse({
          total: 30,
          offset,
          results: [recipeSummary({ slug: `r-${offset}`, title: `Fixture result at ${offset}` })],
        })
      },
    })
    const user = userEvent.setup()
    const { router } = renderAt('/recipes?ingredient=onion')
    expect(await screen.findByText('Page 1 of 3')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Next' }))
    expect(await screen.findByRole('link', { name: `Fixture result at ${PAGE_SIZE}` })).toBeInTheDocument()
    expect(router.state.location.search).toContain('page=2')
    expect(screen.getByText('Page 2 of 3')).toBeInTheDocument()
    expect(document.activeElement?.id).toBe('search-results')  // focus moved to the results
    await act(() => router.navigate(-1))
    expect(await screen.findByRole('link', { name: 'Fixture result at 0' })).toBeInTheDocument()
    expect(api.callsTo('/api/recipes/search').map((u) => u.searchParams.get('offset'))).toEqual(['0', '12', '0'])
  })

  it('handles a page number past the end', async () => {
    mockApi({
      '/api/recipes/filters': () => FILTERS,
      '/api/ingredients': () => [],
      '/api/recipes/search': () => searchResponse({ total: 3, offset: 48, results: [] }),
    })
    renderAt('/recipes?ingredient=onion&page=5')
    expect(await screen.findByRole('heading', { name: 'This page is past the end of the results' })).toBeInTheDocument()
  })
})
