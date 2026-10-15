import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { Footer } from '../components/layout/Footer'
import { renderRoutes } from '../test/render'
import DataSourcesPage from './DataSourcesPage'

describe('Data sources', () => {
  it('credits TheMealDB and USDA and labels AI suggestions', () => {
    renderRoutes([{ path: '/data-sources', element: <DataSourcesPage /> }], '/data-sources')
    expect(screen.getByRole('heading', { level: 1, name: 'Data sources' })).toBeInTheDocument()
    const mealdb = screen.getByRole('region', { name: 'Recipes from TheMealDB' })
    expect(mealdb).toHaveTextContent('Recipe data and imagery: TheMealDB')
    expect(mealdb).toHaveTextContent('not only Indian dishes')
    expect(screen.getByRole('link', { name: 'TheMealDB' })).toHaveAttribute('href', 'https://www.themealdb.com/')
    const ai = screen.getByRole('region', { name: 'AI-generated suggestions' })
    expect(ai).toHaveTextContent('not verified or tested recipes, and not copied from an existing source')
    expect(screen.getByRole('region', { name: 'Nutrition' })).toHaveTextContent('never counted as zero')
  })

  it('is linked from the footer', () => {
    renderRoutes([{ path: '*', element: <Footer /> }], '/')
    expect(screen.getByRole('link', { name: 'Data sources' })).toHaveAttribute('href', '/data-sources')
  })
})
