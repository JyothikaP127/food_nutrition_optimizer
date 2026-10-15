import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { externalRecipe } from '../test/fixtures'
import { json, mockApi } from '../test/mockApi'
import { renderRoutes } from '../test/render'
import ExternalRecipePage from './ExternalRecipePage'

function renderAt(path: string) {
  return renderRoutes([{ path: '/recipes/themealdb/:mealId', element: <ExternalRecipePage /> }], path)
}

describe('TheMealDB recipe page', () => {
  it('shows the recipe, its origin and links, and partial nutrition', async () => {
    mockApi({ '/api/mealdb/recipes/52772': () => externalRecipe('52772') })
    renderAt('/recipes/themealdb/52772')
    expect(await screen.findByRole('heading', { level: 1, name: 'Fixture teriyaki chicken' })).toBeInTheDocument()
    expect(screen.getByText('From TheMealDB')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'View on TheMealDB' })).toHaveAttribute('href', 'https://www.themealdb.com/meal/52772')
    expect(screen.getByRole('link', { name: 'Original source' })).toHaveAttribute('href', 'https://example.org/teriyaki')
    expect(screen.queryByRole('link', { name: 'Video' })).toBeNull()
    expect(screen.getByText('Bake for 30 minutes.')).toBeInTheDocument()
    expect(screen.getByText('not matched')).toBeInTheDocument()
    expect(screen.getByText("Whole recipe (TheMealDB doesn't state servings)")).toBeInTheDocument()
    expect(screen.getAllByText(/Partial/).length).toBeGreaterThan(0)
    expect(screen.getByText(/Recipe data and imagery:/)).toBeInTheDocument()
  })

  it('still shows the recipe when nutrition is unavailable', async () => {
    mockApi({ '/api/mealdb/recipes/1': () => externalRecipe('1', { nutrition: null, image_url: null, source_url: null }) })
    renderAt('/recipes/themealdb/1')
    expect(await screen.findByText("Nutrition couldn't be calculated for this recipe right now.")).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Original source' })).toBeNull()
  })

  it('reports an unknown recipe', async () => {
    mockApi({ '/api/mealdb/recipes/999': () => json({ detail: 'Recipe not found' }, 404) })
    renderAt('/recipes/themealdb/999')
    expect(await screen.findByRole('heading', { name: 'Recipe not found' })).toBeInTheDocument()
  })
})
