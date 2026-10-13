import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { foodNutrition } from '../test/fixtures'
import { json, mockApi } from '../test/mockApi'
import { renderRoutes } from '../test/render'
import NutritionExplorerPage from './NutritionExplorerPage'

function renderPage() {
  return renderRoutes([{ path: '/nutrition', element: <NutritionExplorerPage /> }], '/nutrition')
}

const FOODS = [{ id: 7242, description: 'Lentils, pink or red, raw', category: 'Legumes and Legume Products', source: 'usda_fdc_sr_legacy' }]

describe('Nutrition Explorer', () => {
  it('searches USDA foods, selects one with the keyboard and shows its values', async () => {
    const api = mockApi({
      '/api/foods/search': () => FOODS,
      '/api/foods/7242/nutrition': (url) => foodNutrition(Number(url.searchParams.get('grams'))),
    })
    const user = userEvent.setup()
    renderPage()
    await user.type(screen.getByLabelText('Search foods'), 'lentils{Enter}')
    expect(await screen.findByRole('status')).toHaveTextContent('1 matching USDA food')
    const option = within(screen.getByRole('list', { name: 'Matching foods' })).getByRole('button', { name: /Lentils, pink or red, raw/ })
    option.focus()
    await user.keyboard('{Enter}')
    expect(option).toHaveAttribute('aria-pressed', 'true')
    expect(await screen.findByText('Per 100 g', { selector: 'p' })).toBeInTheDocument()  // the panel's basis label
    expect(await screen.findByText('358')).toBeInTheDocument()
    expect(screen.getByText(/FoodData Central, 2019/)).toBeInTheDocument()
    expect(api.callsTo('/api/foods/search')[0].searchParams.get('q')).toBe('lentils')
  })

  it('recalculates for a different amount and shows unavailable values as such', async () => {
    const api = mockApi({
      '/api/foods/search': () => FOODS,
      '/api/foods/7242/nutrition': (url) => foodNutrition(Number(url.searchParams.get('grams'))),
    })
    const user = userEvent.setup()
    renderPage()
    await user.type(screen.getByLabelText('Search foods'), 'lentils{Enter}')
    await user.click(await screen.findByRole('button', { name: /Lentils, pink or red, raw/ }))
    await screen.findByText('358')
    await user.selectOptions(screen.getByLabelText('Amount'), '50')
    expect(await screen.findByText('179')).toBeInTheDocument()
    expect(screen.getByText('Per 50 g', { selector: 'p' })).toBeInTheDocument()
    expect(api.callsTo('/api/foods/7242/nutrition').map((u) => u.searchParams.get('grams'))).toEqual(['100', '50'])
    expect(screen.getAllByText('Not available').length).toBeGreaterThan(0)  // fiber is null in the fixture
  })

  it('says when nothing matches and reports errors', async () => {
    let call = 0
    mockApi({ '/api/foods/search': () => (++call === 1 ? [] : json({ detail: 'x' }, 503)) })
    const user = userEvent.setup()
    renderPage()
    const input = screen.getByLabelText('Search foods')
    await user.type(input, 'zzzz{Enter}')
    expect(await screen.findByText(/No USDA foods match "zzzz"/)).toBeInTheDocument()
    await user.clear(input)
    await user.type(input, 'okra{Enter}')
    expect(await screen.findByRole('alert')).toHaveTextContent('temporarily unavailable')
  })

  it('requires at least two characters before searching', async () => {
    const user = userEvent.setup()
    mockApi({})
    renderPage()
    await user.type(screen.getByLabelText('Search foods'), 'a')
    expect(screen.getByRole('button', { name: 'Search' })).toBeDisabled()
  })
})
