import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router'
import {
  generateAiRecipes,
  isAbortError,
  MAX_AI_INGREDIENTS,
  searchMealDb,
  type AiRecipe,
  type AiRecipesResponse,
  type ExternalRecipeSummary,
} from '../lib/api'
import { cardClasses, cn } from '../lib/styles'
import { useApi } from '../lib/useApi'
import { NutritionDetails } from './NutritionDetails'
import { Button, ButtonLink } from './ui/Button'
import { Chip } from './ui/Chip'
import { Icon } from './ui/Icon'
import { PreviewNotice, Spinner } from './ui/States'

/** TheMealDB searches at most this many ingredients (one free API call each). */
const MEALDB_MAX_INGREDIENTS = 5
/** AI suggestions are offered when fewer results than this use every ingredient searched for. */
const ENOUGH_FULL_MATCHES = 3

/** Existing recipes from TheMealDB for the searched ingredients, then (only when they are few) an explicit
 * "Generate recipes with AI" action. Nothing is generated automatically, so reloading the page never calls the AI. */
export function ExternalRecipeResults({ ingredients }: { ingredients: string[] }) {
  const key = ingredients.length ? `mealdb:${ingredients.join('|')}` : null
  const { state, reload } = useApi(key, (signal) => searchMealDb(ingredients, signal))
  const settled = state.status === 'success' || state.status === 'error'
  const fewMatches = state.status === 'error' || (state.status === 'success' && state.data.full_matches < ENOUGH_FULL_MATCHES)

  return (
    <div className="space-y-10">
      <section aria-labelledby="mealdb-heading" className="space-y-5">
        <div>
          <h2 id="mealdb-heading" className="font-display text-2xl font-semibold text-ink-900">
            Recipes from TheMealDB
          </h2>
          <p className="mt-1 text-sm text-ink-600">
            Existing recipes from TheMealDB, an international recipe database, ranked by how many of your ingredients
            they use. The filters apply to our own collection only.
            {ingredients.length > MEALDB_MAX_INGREDIENTS && ` Only your first ${MEALDB_MAX_INGREDIENTS} ingredients are searched here.`}
          </p>
        </div>

        {(state.status === 'loading' || state.status === 'idle') && (
          <p role="status" className="flex items-center gap-2 text-ink-600">
            <Spinner className="h-5 w-5 text-herb-700" /> Searching TheMealDB…
          </p>
        )}
        {state.status === 'error' && (
          <div role="alert" className="rounded-2xl bg-paprika-50 p-4 text-paprika-800">
            <p>{state.message}</p>
            <Button variant="secondary" size="sm" className="mt-3" onClick={reload}>
              Retry TheMealDB search
            </Button>
          </div>
        )}
        {state.status === 'success' && state.data.results.length === 0 && (
          <p className="rounded-2xl bg-cream-100 p-4 text-ink-700">
            TheMealDB has no recipes listed under these ingredients. Try a more common name, such as "chicken" or
            "potatoes".
          </p>
        )}
        {state.status === 'success' && state.data.results.length > 0 && (
          <>
            <ul className="grid gap-5 md:grid-cols-2">
              {state.data.results.map((r) => (
                <li key={r.id}>
                  <MealDbCard recipe={r} searched={state.data.query_ingredients.length} />
                </li>
              ))}
            </ul>
            <p className="text-xs text-ink-500">
              Recipe data and imagery:{' '}
              <a href="https://www.themealdb.com/" target="_blank" rel="noopener noreferrer" className="underline">
                TheMealDB
              </a>
            </p>
          </>
        )}
      </section>

      {settled && fewMatches && <AiSuggestions key={ingredients.join('|')} ingredients={ingredients} />}
    </div>
  )
}

function MealDbCard({ recipe, searched }: { recipe: ExternalRecipeSummary; searched: number }) {
  const href = `/recipes/themealdb/${encodeURIComponent(recipe.id)}`
  return (
    <article className={cn(cardClasses, 'flex h-full flex-col overflow-hidden')}>
      {recipe.image_url ? (
        <img src={recipe.image_url} alt="" loading="lazy" decoding="async" width={600} height={450} className="aspect-[4/3] w-full object-cover" />
      ) : (
        <div className="flex aspect-[4/3] w-full items-center justify-center bg-cream-100 text-ink-300" aria-hidden="true">
          <Icon name="utensils" className="h-10 w-10" />
        </div>
      )}
      <div className="flex flex-1 flex-col p-5">
        <div className="flex flex-wrap items-center gap-2 text-sm text-ink-500">
          <Chip>From TheMealDB</Chip>
          {[recipe.area, recipe.category].filter(Boolean).join(' · ')}
        </div>
        <h3 className="mt-2 font-display text-xl font-semibold text-ink-900">
          <Link to={href} className="hover:text-herb-700 hover:underline">
            {recipe.title}
          </Link>
        </h3>
        {searched > 0 && (
          <div className="mt-3 flex-1">
            <p className="text-sm font-semibold text-ink-800">
              Uses {recipe.matched_ingredients.length} of your {searched} ingredient{searched === 1 ? '' : 's'}
            </p>
            <div className="mt-1.5 flex flex-wrap gap-1.5">
              {recipe.matched_ingredients.map((name) => (
                <Chip key={name} tone="have">
                  {name}
                </Chip>
              ))}
            </div>
          </div>
        )}
        <ButtonLink to={href} variant="secondary" size="sm" className="mt-4 self-start">
          View recipe
          <Icon name="arrowRight" className="h-4 w-4" />
        </ButtonLink>
      </div>
    </article>
  )
}

type AiState =
  | { status: 'idle' }
  | { status: 'loading' }
  | { status: 'error'; message: string }
  | { status: 'success'; data: AiRecipesResponse }

function AiSuggestions({ ingredients }: { ingredients: string[] }) {
  const [state, setState] = useState<AiState>({ status: 'idle' })
  const controller = useRef<AbortController | null>(null)
  useEffect(() => () => controller.current?.abort(), [])

  async function generate() {
    controller.current?.abort()
    const current = new AbortController()
    controller.current = current
    setState({ status: 'loading' })
    try {
      const data = await generateAiRecipes(ingredients, current.signal)
      if (!current.signal.aborted) setState({ status: 'success', data })
    } catch (error) {
      if (current.signal.aborted || isAbortError(error)) return
      setState({ status: 'error', message: error instanceof Error ? error.message : 'Something went wrong.' })
    }
  }

  return (
    <section aria-labelledby="ai-heading" className={cn(cardClasses, 'p-5 sm:p-6')}>
      <h2 id="ai-heading" className="flex items-center gap-2 font-display text-2xl font-semibold text-ink-900">
        <Icon name="sparkle" className="h-6 w-6 text-saffron-600" />
        Not enough close matches?
      </h2>
      <p className="mt-2 text-ink-700">
        Generate up to 3 recipe ideas from your ingredients with Google Gemini. These are <strong>AI-generated
        suggestions</strong>: they aren't verified, tested or taken from a recipe source. Nothing is generated until you
        press the button.
        {ingredients.length > MAX_AI_INGREDIENTS && ` Your first ${MAX_AI_INGREDIENTS} ingredients are used.`}
      </p>
      <Button variant="accent" className="mt-4" onClick={generate} disabled={state.status === 'loading'}>
        <Icon name="sparkle" className="h-4 w-4" />
        {state.status === 'success' ? 'Generate new suggestions' : 'Generate recipes with AI'}
      </Button>

      {state.status === 'loading' && (
        <p role="status" className="mt-4 flex items-center gap-2 text-ink-600">
          <Spinner className="h-5 w-5 text-herb-700" /> Generating recipes… this can take up to half a minute.
        </p>
      )}
      {state.status === 'error' && (
        <p role="alert" className="mt-4 rounded-2xl bg-paprika-50 p-4 text-paprika-800">
          {state.message}
        </p>
      )}
      {state.status === 'success' && (
        <div className="mt-6 space-y-5">
          <PreviewNotice title="AI-generated suggestions">{state.data.notice}</PreviewNotice>
          <ul className="space-y-5">
            {state.data.recipes.map((r) => (
              <li key={r.id}>
                <AiRecipeCard recipe={r} />
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  )
}

function AiRecipeCard({ recipe }: { recipe: AiRecipe }) {
  const minutes = (recipe.prep_minutes ?? 0) + (recipe.cook_minutes ?? 0)
  return (
    <article className="rounded-2xl border border-saffron-200 bg-saffron-50/40 p-5">
      <div className="flex flex-wrap gap-2">
        <Chip tone="accent">
          <Icon name="sparkle" className="h-3.5 w-3.5" /> AI-generated
        </Chip>
        {recipe.cuisine && <Chip>{recipe.cuisine}</Chip>}
      </div>
      <h3 className="mt-2 font-display text-xl font-semibold text-ink-900">{recipe.title}</h3>
      <p className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-sm text-ink-500">
        {(recipe.prep_minutes !== null || recipe.cook_minutes !== null) && (
          <span className="inline-flex items-center gap-1.5">
            <Icon name="clock" className="h-4 w-4" /> about {minutes} min
          </span>
        )}
        {recipe.servings !== null && (
          <span className="inline-flex items-center gap-1.5">
            <Icon name="users" className="h-4 w-4" /> {recipe.servings} servings
          </span>
        )}
      </p>
      <details className="mt-3">
        <summary className="cursor-pointer font-semibold text-herb-700">Show ingredients, steps and nutrition</summary>
        <div className="mt-4 grid gap-6 lg:grid-cols-[2fr_3fr]">
          <div>
            <h4 className="font-semibold text-ink-900">Ingredients</h4>
            <ul className="mt-2 divide-y divide-ink-100">
              {recipe.ingredients.map((ln) => (
                <li key={ln.position} className="flex items-start justify-between gap-3 py-2 text-ink-800">
                  {ln.text}
                  {!ln.ingredient && <span className="shrink-0 text-xs text-ink-400">not matched</span>}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h4 className="font-semibold text-ink-900">Steps</h4>
            <ol className="mt-2 list-decimal space-y-2 pl-5 text-ink-800">
              {recipe.instructions.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ol>
          </div>
        </div>
        <div className="mt-6">
          <h4 className="font-semibold text-ink-900">Estimated nutrition</h4>
          {recipe.nutrition ? (
            <NutritionDetails data={recipe.nutrition} wholeRecipeBasis="Whole recipe (servings not stated)" />
          ) : (
            <p className="mt-2 text-sm text-ink-500">Nutrition couldn't be calculated for this suggestion.</p>
          )}
        </div>
      </details>
    </article>
  )
}
