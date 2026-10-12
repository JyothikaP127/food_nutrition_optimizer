import { useState } from 'react'
import { addIngredients, parseIngredientText } from './recipeSearch'

/**
 * State for an ingredient chip list plus the text the user is still typing.
 * `commitDraft()` returns the up-to-date list synchronously, so a form can
 * submit "eggs, rice" + a half-typed "spinach" in one click.
 */
export function useIngredientList(initial: string[] = []) {
  const [ingredients, setIngredients] = useState<string[]>(initial)
  const [draft, setDraft] = useState('')

  function add(names: string[]) {
    setIngredients((current) => addIngredients(current, names))
  }

  function remove(name: string) {
    setIngredients((current) => current.filter((i) => i !== name))
  }

  function commitDraft(): string[] {
    const next = addIngredients(ingredients, parseIngredientText(draft))
    setIngredients(next)
    setDraft('')
    return next
  }

  function reset(next: string[] = []) {
    setIngredients(next)
    setDraft('')
  }

  return { ingredients, draft, setDraft, add, remove, commitDraft, reset }
}

export type IngredientList = ReturnType<typeof useIngredientList>
