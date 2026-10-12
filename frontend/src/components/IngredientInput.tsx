import type { KeyboardEvent } from 'react'
import { MAX_INGREDIENTS } from '../lib/recipeSearch'
import { cn } from '../lib/styles'
import type { IngredientList } from '../lib/useIngredientList'
import { Icon } from './ui/Icon'

type IngredientInputProps = {
  id: string
  list: IngredientList
  label: string
  /** Visually hide the label (it stays available to screen readers). */
  hideLabel?: boolean
  placeholder?: string
  size?: 'md' | 'lg'
}

/**
 * Text field that turns typed ingredients into removable chips.
 * Enter or comma adds the current text, Backspace on an empty field removes the last chip.
 */
export function IngredientInput({
  id,
  list,
  label,
  hideLabel = false,
  placeholder = 'e.g. eggs, spinach, rice',
  size = 'md',
}: IngredientInputProps) {
  const { ingredients, draft, setDraft, remove, commitDraft } = list
  const hintId = `${id}-hint`
  const isFull = ingredients.length >= MAX_INGREDIENTS

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'Enter' || event.key === ',') {
      // Only intercept Enter when there's something to add; otherwise let the form submit.
      if (event.key === ',' || draft.trim()) {
        event.preventDefault()
        commitDraft()
      }
    } else if (event.key === 'Backspace' && !draft && ingredients.length > 0) {
      remove(ingredients[ingredients.length - 1])
    }
  }

  return (
    <div>
      <label htmlFor={id} className={cn('block text-sm font-semibold text-ink-800', hideLabel && 'sr-only')}>
        {label}
      </label>
      <div
        className={cn(
          'mt-1.5 flex flex-wrap items-center gap-2 rounded-2xl border border-ink-300 bg-white p-2 shadow-xs focus-within:border-herb-600 focus-within:ring-3 focus-within:ring-herb-200',
          size === 'lg' && 'p-2.5 sm:p-3',
        )}
      >
        {ingredients.length > 0 && (
          <ul className="contents" aria-label="Added ingredients">
            {ingredients.map((name) => (
              <li key={name}>
                <span className="inline-flex items-center gap-1 rounded-full bg-herb-50 py-1 pr-1 pl-3 text-sm font-medium text-herb-800 ring-1 ring-herb-200 ring-inset">
                  {name}
                  <button
                    type="button"
                    onClick={() => remove(name)}
                    className="rounded-full p-0.5 text-herb-700 hover:bg-herb-100 hover:text-herb-900"
                    aria-label={`Remove ${name}`}
                  >
                    <Icon name="x" className="h-3.5 w-3.5" />
                  </button>
                </span>
              </li>
            ))}
          </ul>
        )}
        <input
          id={id}
          type="text"
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={handleKeyDown}
          onBlur={() => draft.trim() && commitDraft()}
          placeholder={ingredients.length ? 'Add another…' : placeholder}
          disabled={isFull}
          autoComplete="off"
          aria-describedby={hintId}
          className={cn(
            'min-w-40 flex-1 bg-transparent px-2 py-1.5 text-ink-900 placeholder:text-ink-500 focus:outline-none',
            size === 'lg' && 'text-lg',
          )}
        />
        <button
          type="button"
          onClick={commitDraft}
          disabled={!draft.trim() || isFull}
          className="inline-flex h-9 items-center gap-1 rounded-full bg-herb-50 px-3 text-sm font-semibold text-herb-800 hover:bg-herb-100 disabled:cursor-not-allowed disabled:opacity-50"
        >
          <Icon name="plus" className="h-4 w-4" />
          Add
        </button>
      </div>
      <p id={hintId} className="mt-1.5 text-sm text-ink-500">
        {isFull
          ? `You've reached the limit of ${MAX_INGREDIENTS} ingredients.`
          : 'Press Enter or type a comma after each ingredient.'}
      </p>
    </div>
  )
}
