import { useEffect, useRef, useState, type FormEvent, type RefObject } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router'
import { IngredientInput } from '../components/IngredientInput'
import { Button, ButtonLink } from '../components/ui/Button'
import { Chip } from '../components/ui/Chip'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { PageHeader } from '../components/ui/PageHeader'
import { EmptyState, ErrorState, PreviewNotice, Spinner } from '../components/ui/States'
import { getRecipeFilters, searchRecipes, type RecipeFilters, type RecipeSummary } from '../lib/api'
import {
  activeFilterCount,
  EMPTY_SEARCH,
  MAX_TIME_OPTIONS,
  parseRecipeSearch,
  toSearchParams,
  type RecipeSearch,
} from '../lib/recipeSearch'
import { cardClasses, cn, inputClasses, labelClasses } from '../lib/styles'
import { useApi } from '../lib/useApi'
import { useIngredientList } from '../lib/useIngredientList'

const PAGE_SIZE = 12

export default function FindRecipesPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const applied = parseRecipeSearch(searchParams)

  function applySearch(search: RecipeSearch) {
    // `focusResults` moves keyboard/screen-reader focus to the results once they load.
    setSearchParams(toSearchParams(search), { state: { focusResults: true } })
  }

  return (
    <>
      <title>Find recipes · Food Intelligence</title>
      <PageHeader
        eyebrow="Recipe discovery"
        icon="search"
        title="Find recipes"
        description="Add the ingredients you have, narrow things down with filters and see which dishes fit."
      />
      <Container className="py-10 sm:py-12">
        {/* Re-mount the form when the URL changes (e.g. back button) so it always mirrors the applied search. */}
        <SearchForm key={searchParams.toString()} initial={applied} onSubmit={applySearch} />
      </Container>
    </>
  )
}

function SearchForm({ initial, onSubmit }: { initial: RecipeSearch; onSubmit: (search: RecipeSearch) => void }) {
  const list = useIngredientList(initial.ingredients)
  // Filter options come from the data (only cuisines/diets that published recipes actually have).
  const { state: filterState } = useApi<RecipeFilters>('filters', (signal) => getRecipeFilters(signal))
  const filterOptions = filterState.status === 'success' ? filterState.data : null
  const [cuisine, setCuisine] = useState(initial.cuisine)
  const [diets, setDiets] = useState<string[]>(initial.diets)
  const [maxTime, setMaxTime] = useState(initial.maxTime)
  const [filtersOpen, setFiltersOpen] = useState(false)
  const resultsRef = useRef<HTMLElement>(null)

  const pendingFilterCount = activeFilterCount({ ...EMPTY_SEARCH, cuisine, diets, maxTime })

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSubmit({ ingredients: list.commitDraft(), cuisine, diets, maxTime, page: 1 })
  }

  function toggleDiet(diet: string) {
    setDiets((current) => (current.includes(diet) ? current.filter((d) => d !== diet) : [...current, diet]))
  }

  function resetFilters() {
    setCuisine('')
    setDiets([])
    setMaxTime('')
  }

  return (
    <form onSubmit={handleSubmit} role="search" aria-label="Recipe search">
      <div className={cn(cardClasses, 'p-4 sm:p-6')}>
        <div className="flex flex-col gap-4 lg:flex-row lg:items-start">
          <div className="flex-1">
            <IngredientInput id="recipe-ingredients" list={list} label="Ingredients you have" />
          </div>
          <Button type="submit" variant="accent" size="lg" className="lg:mt-7">
            <Icon name="search" />
            Find recipes
          </Button>
        </div>
      </div>

      <div className="mt-8 grid gap-8 lg:grid-cols-[280px_1fr]">
        {/* Filters */}
        <div>
          <Button
            variant="secondary"
            className="w-full lg:hidden"
            aria-expanded={filtersOpen}
            aria-controls="recipe-filters"
            onClick={() => setFiltersOpen((open) => !open)}
          >
            <Icon name="filter" className="h-4 w-4" />
            {filtersOpen ? 'Hide filters' : 'Show filters'}
            {pendingFilterCount > 0 && ` (${pendingFilterCount})`}
          </Button>

          <div id="recipe-filters" className={cn(cardClasses, 'mt-4 p-5 lg:mt-0 lg:block', !filtersOpen && 'hidden')}>
            <div className="flex items-center justify-between">
              <h2 className="text-lg font-bold text-ink-900">Filters</h2>
              <button
                type="button"
                onClick={resetFilters}
                disabled={pendingFilterCount === 0}
                className="text-sm font-semibold text-herb-700 hover:underline disabled:cursor-not-allowed disabled:text-ink-400 disabled:no-underline"
              >
                Reset
              </button>
            </div>

            {filterState.status === 'loading' && (
              <p className="mt-5 flex items-center gap-2 text-sm text-ink-500">
                <Spinner className="h-4 w-4" /> Loading filters…
              </p>
            )}
            {filterState.status === 'error' && (
              <p className="mt-5 text-sm text-paprika-700">Filters couldn't be loaded. {filterState.message}</p>
            )}
            {filterOptions && filterOptions.cuisines.length === 0 && filterOptions.diets.length === 0 && (
              <p className="mt-5 text-sm text-ink-500">
                Cuisine and diet filters appear once published recipes are available.
              </p>
            )}

            {filterOptions && filterOptions.cuisines.length > 0 && (
            <div className="mt-5">
              <label htmlFor="cuisine" className={labelClasses}>
                Cuisine
              </label>
              <select
                id="cuisine"
                value={cuisine}
                onChange={(event) => setCuisine(event.target.value)}
                className={cn(inputClasses, 'mt-1.5')}
              >
                <option value="">Any cuisine</option>
                {filterOptions.cuisines.map((c) => (
                  <option key={c.value} value={c.value}>
                    {c.label} ({c.count})
                  </option>
                ))}
              </select>
            </div>
            )}

            {filterOptions && filterOptions.diets.length > 0 && (
            <fieldset className="mt-6">
              <legend className={labelClasses}>Dietary preferences (as stated by the source)</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {filterOptions.diets.map(({ value: diet, label }) => {
                  const checked = diets.includes(diet)
                  return (
                    <label
                      key={diet}
                      className={cn(
                        'cursor-pointer rounded-full px-3 py-1.5 text-sm font-medium ring-1 ring-inset transition-colors has-focus-visible:outline-3 has-focus-visible:outline-offset-2 has-focus-visible:outline-paprika-500',
                        checked
                          ? 'bg-herb-800 text-white ring-herb-800'
                          : 'bg-white text-ink-700 ring-ink-200 hover:bg-herb-50',
                      )}
                    >
                      <input
                        type="checkbox"
                        className="sr-only"
                        checked={checked}
                        onChange={() => toggleDiet(diet)}
                      />
                      {checked && <Icon name="check" className="mr-1 inline h-3.5 w-3.5 align-[-2px]" />}
                      {label}
                    </label>
                  )
                })}
              </div>
            </fieldset>
            )}

            <fieldset className="mt-6">
              <legend className={labelClasses}>Preparation time</legend>
              <div className="mt-2 space-y-1">
                {MAX_TIME_OPTIONS.map((option) => (
                  <label
                    key={option.value || 'any'}
                    className="flex cursor-pointer items-center gap-3 rounded-lg px-2 py-1.5 text-ink-700 hover:bg-cream-100"
                  >
                    <input
                      type="radio"
                      name="maxTime"
                      value={option.value}
                      checked={maxTime === option.value}
                      onChange={() => setMaxTime(option.value)}
                      className="h-4 w-4 accent-herb-700"
                    />
                    {option.label}
                  </label>
                ))}
              </div>
            </fieldset>

            <Button type="submit" variant="primary" className="mt-6 w-full">
              Apply filters
            </Button>
          </div>
        </div>

        {/* Results */}
        <section id="search-results" ref={resultsRef} aria-labelledby="results-heading" tabIndex={-1} className="focus:outline-none">
          <h2 id="results-heading" className="sr-only">
            Results
          </h2>
          <Results applied={initial} onSearch={onSubmit} resultsRef={resultsRef} />
        </section>
      </div>
    </form>
  )
}

function Results({
  applied,
  onSearch,
  resultsRef,
}: {
  applied: RecipeSearch
  onSearch: (search: RecipeSearch) => void
  resultsRef: RefObject<HTMLElement | null>
}) {
  const offset = (applied.page - 1) * PAGE_SIZE
  const key = applied.ingredients.length ? toSearchParams(applied).toString() : null
  const { state, reload } = useApi(key, (signal) =>
    searchRecipes(
      {
        ingredients: applied.ingredients,
        cuisine: applied.cuisine || undefined,
        diets: applied.diets,
        maxMinutes: applied.maxTime ? Number(applied.maxTime) : undefined,
        limit: PAGE_SIZE,
        offset,
      },
      signal,
    ),
  )

  useFocusResultsAfterSearch(state.status === 'success' || state.status === 'error', resultsRef)

  if (applied.ingredients.length === 0) {
    return (
      <EmptyState
        icon="basket"
        title="Start with your ingredients"
        description="Add a few ingredients above and press Find recipes. You'll see which dishes you can cook and what you'd still need."
        actions={
          <Button variant="secondary" onClick={() => onSearch({ ...EMPTY_SEARCH, ingredients: ['onion', 'tomato', 'rice'] })}>
            Try an example search
          </Button>
        }
      />
    )
  }
  if (state.status === 'loading' || state.status === 'idle') {
    return (
      <div role="status" className="flex items-center justify-center gap-3 rounded-3xl bg-white/60 py-16 text-ink-600">
        <Spinner className="h-6 w-6 text-herb-700" /> Searching recipes…
      </div>
    )
  }
  if (state.status === 'error') {
    return (
      <ErrorState
        title="Search didn't work"
        description={state.message}
        actions={<Button variant="primary" onClick={reload}>Try again</Button>}
      />
    )
  }

  const data = state.data
  const unknownNotice = data.unrecognized_terms.length > 0 && (
    <PreviewNotice title="Some ingredients aren't in our ingredient list yet">
      We couldn't match <strong>{data.unrecognized_terms.join(', ')}</strong>, so they were left out of the search.
      Try a more common name (for example "toor dal" or "jeera").
    </PreviewNotice>
  )

  if (data.public_recipe_count === 0) {
    return (
      <div className="space-y-6">
        {unknownNotice}
        <EmptyState
          icon="utensils"
          title="Our recipe collection is being expanded"
          description={
            <>
              <p>
                No recipes are published yet. We only publish recipes once their source has confirmed permission
                to share them, so this list is empty for now.
              </p>
              {data.query_ingredients.length > 0 && (
                <p className="mt-2 text-sm text-ink-500">Recognised: {data.query_ingredients.join(', ')}.</p>
              )}
            </>
          }
          actions={<ButtonLink to="/nutrition" variant="secondary">Explore ingredient nutrition</ButtonLink>}
        />
      </div>
    )
  }

  if (data.results.length === 0 && data.total > 0) {
    return (
      <EmptyState
        icon="search"
        title="This page is past the end of the results"
        description={`There are ${data.total} matching recipes.`}
        actions={<Button variant="secondary" onClick={() => onSearch({ ...applied, page: 1 })}>Go to the first page</Button>}
      />
    )
  }

  if (data.results.length === 0) {
    return (
      <div className="space-y-6">
        {unknownNotice}
        <EmptyState
          icon="search"
          title="No matching recipes"
          description="No published recipe uses these ingredients with the selected filters. Try fewer filters or add more ingredients."
        />
      </div>
    )
  }

  const firstShown = data.offset + 1
  const lastShown = data.offset + data.results.length
  return (
    <div className="space-y-6">
      {unknownNotice}
      <p className="text-sm text-ink-600" aria-live="polite">
        Showing <strong>{firstShown}–{lastShown}</strong> of {data.total} recipes, best matches first (fewest missing
        ingredients, then the most ingredients you have).
      </p>
      <ul className="grid gap-5 md:grid-cols-2">
        {data.results.map((r) => (
          <li key={r.slug}>
            <RecipeCard recipe={r} />
          </li>
        ))}
      </ul>
      {(data.offset > 0 || lastShown < data.total) && (
        <nav aria-label="Result pages" className="flex items-center justify-between">
          <Button variant="secondary" size="sm" disabled={applied.page <= 1} onClick={() => onSearch({ ...applied, page: applied.page - 1 })}>
            <Icon name="chevronLeft" className="h-4 w-4" /> Previous
          </Button>
          <span className="text-sm text-ink-600">
            Page {applied.page} of {Math.max(1, Math.ceil(data.total / PAGE_SIZE))}
          </span>
          <Button variant="secondary" size="sm" disabled={lastShown >= data.total} onClick={() => onSearch({ ...applied, page: applied.page + 1 })}>
            Next <Icon name="chevronRight" className="h-4 w-4" />
          </Button>
        </nav>
      )}
    </div>
  )
}

const MAX_CHIPS = 6

function ChipList({ items, tone }: { items: string[]; tone: 'have' | 'missing' }) {
  const shown = items.slice(0, MAX_CHIPS)
  return (
    <div className="mt-1.5 flex flex-wrap gap-1.5">
      {shown.map((name) => (
        <Chip key={name} tone={tone}>
          {name}
        </Chip>
      ))}
      {items.length > MAX_CHIPS && <span className="self-center text-xs text-ink-500">+{items.length - MAX_CHIPS} more</span>}
    </div>
  )
}

function RecipeCard({ recipe }: { recipe: RecipeSummary }) {
  const known = recipe.matched_ingredients.length + recipe.missing_ingredients.length
  return (
    <article className={cn(cardClasses, 'flex h-full flex-col p-5')}>
      <h3 className="font-display text-xl font-semibold text-ink-900">
        <Link to={`/recipes/${encodeURIComponent(recipe.slug)}`} className="hover:text-herb-700 hover:underline">
          {recipe.title}
        </Link>
      </h3>
      <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-500">
        {recipe.cuisine && <span>{recipe.cuisine}</span>}
        {recipe.total_minutes !== null && (
          <span className="inline-flex items-center gap-1.5">
            <Icon name="clock" className="h-4 w-4" />
            {recipe.total_minutes} min
          </span>
        )}
        {recipe.servings !== null && (
          <span className="inline-flex items-center gap-1.5">
            <Icon name="users" className="h-4 w-4" />
            {recipe.servings} servings
          </span>
        )}
      </p>

      <div className="mt-4">
        <p className="text-sm font-semibold text-ink-800">
          You have {recipe.matched_ingredients.length} of {known} recognised ingredients
        </p>
        <div
          className="mt-1.5 h-2 overflow-hidden rounded-full bg-ink-100"
          role="img"
          aria-label={`${Math.round(recipe.coverage * 100)}% of recognised ingredients`}
        >
          <div className="h-full rounded-full bg-herb-500" style={{ width: `${Math.round(recipe.coverage * 100)}%` }} />
        </div>
      </div>

      <div className="mt-4 flex-1">
        <p className="text-xs font-semibold tracking-wide text-ink-500 uppercase">You have</p>
        <ChipList items={recipe.matched_ingredients} tone="have" />
        {recipe.missing_ingredients.length > 0 && (
          <>
            <p className="mt-3 text-xs font-semibold tracking-wide text-ink-500 uppercase">Missing</p>
            <ChipList items={recipe.missing_ingredients} tone="missing" />
          </>
        )}
        {recipe.assumed_staples.length > 0 && (
          <p className="mt-3 text-xs text-ink-500">
            Assumed in your pantry: {recipe.assumed_staples.join(', ')}
          </p>
        )}
        {recipe.unrecognized_lines > 0 && (
          <p className="mt-1 text-xs text-ink-500">
            {recipe.unrecognized_lines} more ingredient{recipe.unrecognized_lines === 1 ? '' : 's'} couldn't be compared.
          </p>
        )}
      </div>

      <ButtonLink to={`/recipes/${encodeURIComponent(recipe.slug)}`} variant="secondary" size="sm" className="mt-5 self-start">
        View recipe
        <Icon name="arrowRight" className="h-4 w-4" />
      </ButtonLink>
    </article>
  )
}

/** After a search or page change started by the user, move focus to the results region once they load. */
function useFocusResultsAfterSearch(ready: boolean, regionRef: RefObject<HTMLElement | null>) {
  const location = useLocation()
  const focusedFor = useRef<string | null>(null)
  const wantsFocus = (location.state as { focusResults?: boolean } | null)?.focusResults === true
  useEffect(() => {
    if (!ready || !wantsFocus || focusedFor.current === location.key) return
    // Use this page instance's own element (not a document lookup, which can find the outgoing copy
    // during navigation) and wait a frame so the new results are painted before focusing. The location
    // is only marked as handled once focus has actually been applied (the frame may be cancelled).
    const frame = requestAnimationFrame(() => {
      focusedFor.current = location.key
      regionRef.current?.focus()
      regionRef.current?.scrollIntoView?.({ block: 'start', behavior: 'smooth' })
    })
    return () => cancelAnimationFrame(frame)
  }, [ready, wantsFocus, location.key, regionRef])
}
