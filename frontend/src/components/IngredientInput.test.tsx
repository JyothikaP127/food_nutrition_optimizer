import { render, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { useIngredientList } from '../lib/useIngredientList'
import { json, mockApi } from '../test/mockApi'
import { IngredientInput } from './IngredientInput'

function Harness({ initial = [] as string[] }) {
  const list = useIngredientList(initial)
  return <IngredientInput id="ing" list={list} label="Ingredients you have" />
}

const chips = () =>
  within(screen.queryByRole('list', { name: 'Added ingredients' }) ?? document.createElement('ul'))
    .queryAllByRole('listitem')
    .map((li) => li.textContent)

describe('IngredientInput', () => {
  it('is labelled and described for assistive technology', () => {
    mockApi({ '/api/ingredients': () => [] })
    render(<Harness />)
    const input = screen.getByRole('combobox', { name: 'Ingredients you have' })
    expect(input).toHaveAccessibleDescription(/Press Enter or type a comma/)
    expect(input).toHaveAttribute('aria-expanded', 'false')
  })

  it('adds chips with Enter and comma, and removes them with Backspace or the remove button', async () => {
    mockApi({ '/api/ingredients': () => [] })
    const user = userEvent.setup()
    render(<Harness />)
    const input = screen.getByRole('combobox')
    await user.type(input, '  Red  Onion {Enter}rice,')
    expect(chips()).toEqual(['red onion', 'rice'])
    await user.type(input, '{Backspace}')
    expect(chips()).toEqual(['red onion'])
    await user.click(screen.getByRole('button', { name: 'Remove red onion' }))
    expect(chips()).toEqual([])
  })

  it('suggests catalogue ingredients by regional alias and picks one with the keyboard', async () => {
    const api = mockApi({
      '/api/ingredients': () => [
        { name: 'cumin seeds', matched_term: 'jeera', has_verified_nutrition: true },
        { name: 'toor dal', matched_term: 'toor dal', has_verified_nutrition: false },
      ],
    })
    const user = userEvent.setup()
    render(<Harness />)
    const input = screen.getByRole('combobox')
    await user.type(input, 'jee')
    const listbox = await screen.findByRole('listbox', { name: 'Ingredient suggestions' })
    expect(input).toHaveAttribute('aria-expanded', 'true')
    expect(within(listbox).getAllByRole('option')[0]).toHaveTextContent('cumin seeds(jeera)')
    expect(within(listbox).getAllByRole('option')[1]).toHaveTextContent('no nutrition data yet')
    await user.keyboard('{ArrowDown}')
    expect(input).toHaveAttribute('aria-activedescendant', 'ing-suggestions-0')
    await user.keyboard('{Enter}')
    expect(chips()).toEqual(['cumin seeds'])
    expect(input).toHaveValue('')
    expect(api.callsTo('/api/ingredients')[0].searchParams.get('q')).toBe('jee')
  })

  it('closes suggestions with Escape and keeps typing working if suggestions fail', async () => {
    mockApi({ '/api/ingredients': () => json({ detail: 'down' }, 503) })
    const user = userEvent.setup()
    render(<Harness />)
    const input = screen.getByRole('combobox')
    await user.type(input, 'okra')
    await waitFor(() => expect(input).toHaveAttribute('aria-expanded', 'false'))
    await user.keyboard('{Enter}')
    expect(chips()).toEqual(['okra'])
  })
})
