import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { mockApi } from '../test/mockApi'
import { renderRoutes } from '../test/render'
import HomePage from './HomePage'

function renderHome() {
  return renderRoutes(
    [
      { path: '/', element: <HomePage /> },
      { path: '/recipes', element: <p>Recipes page</p> },
    ],
    '/',
  )
}

describe('Home', () => {
  it('hands typed ingredients (including a half-typed one) to Find Recipes', async () => {
    mockApi({ '/api/ingredients': () => [] })
    const user = userEvent.setup()
    const { router } = renderHome()
    const input = screen.getByRole('combobox', { name: 'What ingredients do you have?' })
    await user.type(input, 'onion{Enter}toor dal')
    await user.click(screen.getByRole('button', { name: /Discover recipes/ }))
    expect(await screen.findByText('Recipes page')).toBeInTheDocument()
    expect(router.state.location.pathname).toBe('/recipes')
    expect(new URLSearchParams(router.state.location.search).getAll('ingredient')).toEqual(['onion', 'toor dal'])
  })

  it('adds quick-pick ingredients and goes to an empty search when nothing is entered', async () => {
    mockApi({ '/api/ingredients': () => [] })
    const user = userEvent.setup()
    const { router } = renderHome()
    await user.click(screen.getByRole('button', { name: 'Add rice' }))
    expect(screen.getByRole('button', { name: 'Remove rice' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Remove rice' }))
    await user.click(screen.getByRole('button', { name: /Discover recipes/ }))
    expect(router.state.location.pathname).toBe('/recipes')
    expect(router.state.location.search).toBe('')
  })

  it('has one page heading and logical section headings', () => {
    mockApi({ '/api/ingredients': () => [] })
    renderHome()
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(screen.getAllByRole('heading', { level: 2 }).length).toBeGreaterThanOrEqual(3)
  })
})
