import { useState, type FormEvent } from 'react'
import { useSearchParams } from 'react-router'
import { IngredientInput } from '../components/IngredientInput'
import { RecipeImagePlaceholder } from '../components/illustrations'
import { Button, ButtonLink } from '../components/ui/Button'
import { Chip } from '../components/ui/Chip'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { PageHeader } from '../components/ui/PageHeader'
import { EmptyState, PreviewNotice } from '../components/ui/States'
import {
  activeFilterCount,
  CUISINES,
  DIETS,
  EMPTY_SEARCH,
  LAYOUT_EXAMPLE_ID,
  MAX_TIME_OPTIONS,
  parseRecipeSearch,
  toSearchParams,
  type RecipeSearch,
} from '../lib/recipeSearch'
import { cardClasses, cn, inputClasses, labelClasses } from '../lib/styles'
import { useIngredientList } from '../lib/useIngredientList'

export default function FindRecipesPage() {
  const [searchParams, setSearchParams] = useSearchParams()
  const applied = parseRecipeSearch(searchParams)

  function applySearch(search: RecipeSearch) {
    setSearchParams(toSearchParams(search))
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
  const [cuisine, setCuisine] = useState(initial.cuisine)
  const [diets, setDiets] = useState<string[]>(initial.diets)
  const [maxTime, setMaxTime] = useState(initial.maxTime)
  const [filtersOpen, setFiltersOpen] = useState(false)

  const pendingFilterCount = activeFilterCount({ ...EMPTY_SEARCH, cuisine, diets, maxTime })

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSubmit({ ingredients: list.commitDraft(), cuisine, diets, maxTime })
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
                {CUISINES.map((c) => (
                  <option key={c} value={c}>
                    {c}
                  </option>
                ))}
              </select>
            </div>

            <fieldset className="mt-6">
              <legend className={labelClasses}>Dietary preferences</legend>
              <div className="mt-2 flex flex-wrap gap-2">
                {DIETS.map((diet) => {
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
                      {diet}
                    </label>
                  )
                })}
              </div>
            </fieldset>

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
        <section aria-labelledby="results-heading">
          <h2 id="results-heading" className="sr-only">
            Results
          </h2>
          <Results applied={initial} onExample={onSubmit} />
        </section>
      </div>
    </form>
  )
}

function Results({ applied, onExample }: { applied: RecipeSearch; onExample: (search: RecipeSearch) => void }) {
  if (applied.ingredients.length === 0) {
    return (
      <EmptyState
        icon="basket"
        title="Start with your ingredients"
        description="Add a few ingredients above and press Find recipes. You'll see which dishes you can cook and what you'd still need."
        actions={
          <Button
            variant="secondary"
            onClick={() => onExample({ ...EMPTY_SEARCH, ingredients: ['eggs', 'spinach', 'tomatoes'] })}
          >
            Try an example search
          </Button>
        }
      />
    )
  }

  const timeLabel = MAX_TIME_OPTIONS.find((o) => o.value === applied.maxTime)?.label

  return (
    <div className="space-y-6">
      <div>
        <p className="text-sm font-semibold text-ink-600">Your search</p>
        <ul className="mt-2 flex flex-wrap gap-2" aria-label="Applied search criteria">
          {applied.ingredients.map((name) => (
            <li key={name}>
              <Chip tone="have">{name}</Chip>
            </li>
          ))}
          {applied.cuisine && (
            <li>
              <Chip tone="accent">{applied.cuisine}</Chip>
            </li>
          )}
          {applied.diets.map((diet) => (
            <li key={diet}>
              <Chip tone="accent">{diet}</Chip>
            </li>
          ))}
          {applied.maxTime && timeLabel && (
            <li>
              <Chip tone="accent">{timeLabel}</Chip>
            </li>
          )}
        </ul>
      </div>

      <PreviewNotice title="Recipe matching isn't connected yet">
        Your criteria are ready, but no recipes were searched. Matching against a recipe database arrives in Phase 3.
        The card below is a <strong>layout example</strong> showing how results will look. It is not a real recipe.
      </PreviewNotice>

      <div className="grid gap-6 md:grid-cols-2">
        <ExampleRecipeCard />
        <div className={cn(cardClasses, 'p-6')}>
          <h3 className="font-display text-xl font-semibold text-ink-900">Reading your results</h3>
          <p className="mt-2 text-ink-600">Each recipe will show how well it matches what's in your kitchen.</p>
          <dl className="mt-5 space-y-4">
            <div>
              <dt>
                <Chip tone="have">You have</Chip>
              </dt>
              <dd className="mt-1.5 text-sm text-ink-600">Ingredients from your list that the recipe uses.</dd>
            </div>
            <div>
              <dt>
                <Chip tone="missing">Missing</Chip>
              </dt>
              <dd className="mt-1.5 text-sm text-ink-600">Ingredients you'd still need to buy or swap.</dd>
            </div>
            <div>
              <dt className="text-sm font-semibold text-ink-800">Match</dt>
              <dd className="mt-1 text-sm text-ink-600">
                How much of the recipe you can already cover. Best matches will be listed first.
              </dd>
            </div>
          </dl>
        </div>
      </div>
    </div>
  )
}

function ExampleRecipeCard() {
  return (
    <article className={cn(cardClasses, 'flex flex-col overflow-hidden')}>
      <RecipeImagePlaceholder className="aspect-[16/10]" label="Layout example" />
      <div className="flex flex-1 flex-col p-5">
        <h3 className="font-display text-xl font-semibold text-ink-900">Recipe title</h3>
        <p className="mt-1 flex items-center gap-4 text-sm text-ink-500">
          <span className="inline-flex items-center gap-1.5">
            <Icon name="clock" className="h-4 w-4" />— min
          </span>
          <span className="inline-flex items-center gap-1.5">
            <Icon name="users" className="h-4 w-4" />— servings
          </span>
        </p>

        <div className="mt-4">
          <p className="text-xs font-semibold tracking-wide text-ink-500 uppercase">You have</p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            <Chip tone="have">Ingredient</Chip>
            <Chip tone="have">Ingredient</Chip>
          </div>
          <p className="mt-3 text-xs font-semibold tracking-wide text-ink-500 uppercase">Missing</p>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            <Chip tone="missing">Ingredient</Chip>
          </div>
        </div>

        <ButtonLink to={`/recipes/${LAYOUT_EXAMPLE_ID}`} variant="secondary" size="sm" className="mt-5 self-start">
          View recipe page layout
          <Icon name="arrowRight" className="h-4 w-4" />
        </ButtonLink>
      </div>
    </article>
  )
}
