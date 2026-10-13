import { useEffect, useState, type KeyboardEvent } from 'react'
import { suggestIngredients, type IngredientSuggestion } from '../lib/api'
import { MAX_INGREDIENTS } from '../lib/recipeSearch'
import { cn } from '../lib/styles'
import { useApi } from '../lib/useApi'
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

const SUGGEST_MIN_CHARS = 2
const SUGGEST_DELAY_MS = 250

/**
 * Text field that turns typed ingredients into removable chips, with catalogue suggestions.
 * Enter or comma adds the current text; Backspace on an empty field removes the last chip.
 * Suggestions follow the ARIA combobox pattern: Arrow keys move, Enter picks, Escape closes.
 * If suggestions can't be loaded, typing still works; nothing is blocked.
 */
export function IngredientInput({
  id,
  list,
  label,
  hideLabel = false,
  placeholder = 'e.g. eggs, spinach, rice',
  size = 'md',
}: IngredientInputProps) {
  const { ingredients, draft, setDraft, add, remove, commitDraft } = list
  const hintId = `${id}-hint`
  const listboxId = `${id}-suggestions`
  const isFull = ingredients.length >= MAX_INGREDIENTS

  // Debounce what we ask the API for, so we don't send a request per keystroke.
  const [query, setQuery] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(-1)
  useEffect(() => {
    const term = draft.trim()
    const timer = window.setTimeout(() => setQuery(term.length >= SUGGEST_MIN_CHARS ? term : ''), SUGGEST_DELAY_MS)
    return () => window.clearTimeout(timer)
  }, [draft])
  const { state } = useApi<IngredientSuggestion[]>(query ? `suggest:${query}` : null, (signal) => suggestIngredients(query, signal))
  const suggestions =
    state.status === 'success' && query === draft.trim()
      ? state.data.filter((s) => !ingredients.includes(s.name))
      : []
  const expanded = open && suggestions.length > 0

  function pick(s: IngredientSuggestion) {
    add([s.name])
    setDraft('')
    setOpen(false)
    setActive(-1)
  }

  function handleKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (expanded && (event.key === 'ArrowDown' || event.key === 'ArrowUp')) {
      event.preventDefault()
      const step = event.key === 'ArrowDown' ? 1 : -1
      setActive((i) => (i + step + suggestions.length) % suggestions.length)
      return
    }
    if (event.key === 'Escape' && expanded) {
      event.preventDefault()
      setOpen(false)
      setActive(-1)
      return
    }
    if (event.key === 'Enter' && expanded && active >= 0) {
      event.preventDefault()
      pick(suggestions[active])
      return
    }
    if (event.key === 'Enter' || event.key === ',') {
      // Only intercept Enter when there's something to add; otherwise let the form submit.
      if (event.key === ',' || draft.trim()) {
        event.preventDefault()
        commitDraft()
        setOpen(false)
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
      <div className="relative">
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
            role="combobox"
            aria-autocomplete="list"
            aria-expanded={expanded}
            aria-controls={listboxId}
            aria-activedescendant={expanded && active >= 0 ? `${listboxId}-${active}` : undefined}
            value={draft}
            onChange={(event) => {
              setDraft(event.target.value)
              setOpen(true)
              setActive(-1)
            }}
            onKeyDown={handleKeyDown}
            onBlur={() => {
              setOpen(false)
              if (draft.trim()) commitDraft()
            }}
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
            onClick={() => {
              commitDraft()
              setOpen(false)
            }}
            disabled={!draft.trim() || isFull}
            className="inline-flex h-9 items-center gap-1 rounded-full bg-herb-50 px-3 text-sm font-semibold text-herb-800 hover:bg-herb-100 disabled:cursor-not-allowed disabled:opacity-50"
          >
            <Icon name="plus" className="h-4 w-4" />
            Add
          </button>
        </div>
        <ul
          id={listboxId}
          role="listbox"
          aria-label="Ingredient suggestions"
          hidden={!expanded}
          className="absolute right-0 left-0 z-30 mt-1 max-h-64 overflow-y-auto rounded-2xl border border-ink-200 bg-white py-1 shadow-lg"
        >
          {suggestions.map((s, i) => (
            <li
              key={s.name}
              id={`${listboxId}-${i}`}
              role="option"
              aria-selected={i === active}
              // mousedown (not click) so the input's blur doesn't commit the half-typed text first
              onMouseDown={(event) => {
                event.preventDefault()
                pick(s)
              }}
              className={cn('cursor-pointer px-4 py-2 text-sm text-ink-800', i === active ? 'bg-herb-100' : 'hover:bg-herb-50')}
            >
              <span className="font-semibold">{s.name}</span>
              {s.matched_term !== s.name && <span className="ml-2 text-ink-500">({s.matched_term})</span>}
              {!s.has_verified_nutrition && <span className="ml-2 text-xs text-ink-500">· no nutrition data yet</span>}
            </li>
          ))}
        </ul>
      </div>
      <p id={hintId} className="mt-1.5 text-sm text-ink-500">
        {isFull
          ? `You've reached the limit of ${MAX_INGREDIENTS} ingredients.`
          : 'Press Enter or type a comma after each ingredient. Suggestions include regional names.'}
      </p>
    </div>
  )
}
