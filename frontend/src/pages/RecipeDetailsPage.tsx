import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { FavoriteButton } from '../components/FavoriteButton'
import { NutritionPanel } from '../components/NutritionPanel'
import { ServingControl } from '../components/ServingControl'
import { Button, ButtonLink } from '../components/ui/Button'
import { Chip } from '../components/ui/Chip'
import { Container } from '../components/ui/Container'
import { Icon, type IconName } from '../components/ui/Icon'
import { EmptyState, ErrorState, PageLoader, PreviewNotice, Spinner } from '../components/ui/States'
import { getRecipe, getRecipeNutrition, type RecipeDetail, type RecipeNutrition } from '../lib/api'
import { cardClasses, cn } from '../lib/styles'
import { useApi } from '../lib/useApi'

const NUTRITION_LINE_LABELS: Record<string, string> = {
  ok: 'Counted',
  optional: 'Optional, not counted',
  unrecognized_ingredient: 'Not in our ingredient list',
  no_verified_food: 'No verified nutrition data',
  no_quantity: 'No quantity given',
  quantity_range: 'Quantity is a range',
  unit_not_convertible: "Unit can't be converted to grams",
  ambiguous_portion: 'USDA portion weights disagree',
  to_taste: '"To taste", not quantified',
}

export default function RecipeDetailsPage() {
  const { recipeId = '' } = useParams()
  const { state, reload } = useApi(`recipe:${recipeId}`, (signal) => getRecipe(recipeId, signal))

  if (state.status === 'loading' || state.status === 'idle') return <PageLoader label="Loading recipe…" />
  if (state.status === 'error') {
    const notFound = state.httpStatus === 404
    return (
      <Container className="py-16">
        <title>{notFound ? 'Recipe not found' : 'Recipe unavailable'} · Food Intelligence</title>
        {notFound ? (
          <EmptyState
            headingLevel="h1"
            icon="utensils"
            title="Recipe not found"
            description="This recipe doesn't exist or isn't published."
            actions={<ButtonLink to="/recipes" variant="primary">Find recipes</ButtonLink>}
          />
        ) : (
          <ErrorState
            headingLevel="h1"
            title="We couldn't load this recipe"
            description={state.message}
            actions={<Button variant="primary" onClick={reload}>Try again</Button>}
          />
        )}
      </Container>
    )
  }
  // key: switching directly to another recipe remounts the view, resetting servings and other recipe state.
  return <RecipeView key={state.data.slug} recipe={state.data} />
}

function RecipeView({ recipe }: { recipe: RecipeDetail }) {
  const [servings, setServings] = useState(recipe.servings ?? 1)
  return (
    <>
      <title>{`${recipe.title} · Food Intelligence`}</title>
      <Container className="py-8 sm:py-10">
        <Link to="/recipes" className="inline-flex items-center gap-1.5 text-sm font-semibold text-herb-700 hover:underline">
          <Icon name="arrowLeft" className="h-4 w-4" />
          Back to recipe search
        </Link>

        <header className="mt-6">
          <div className="flex flex-wrap gap-2">
            {recipe.cuisine && <Chip tone="accent">{recipe.cuisine}</Chip>}
            {recipe.course && <Chip>{recipe.course}</Chip>}
            {recipe.diet_tags.map((t) => (
              <Chip key={t}>{t}</Chip>
            ))}
          </div>
          <h1 className="mt-4 font-display text-4xl font-semibold tracking-tight text-ink-900 sm:text-5xl">{recipe.title}</h1>
          {recipe.description && <p className="mt-3 max-w-3xl text-lg text-ink-600">{recipe.description}</p>}
          <div className="mt-4">
            <FavoriteButton slug={recipe.slug} title={recipe.title} />
          </div>
          <dl className="mt-6 grid max-w-xl grid-cols-3 gap-3">
            <Fact icon="clock" label="Prep time" value={recipe.prep_minutes !== null ? `${recipe.prep_minutes} min` : '—'} />
            <Fact icon="flame" label="Cook time" value={recipe.cook_minutes !== null ? `${recipe.cook_minutes} min` : '—'} />
            <Fact icon="users" label="Servings" value={recipe.servings !== null ? String(recipe.servings) : '—'} />
          </dl>
          {recipe.diet_tags.length > 0 && (
            <p className="mt-2 text-xs text-ink-500">Dietary labels are as stated by the recipe source.</p>
          )}
        </header>

        <div className="mt-10 grid gap-8 lg:grid-cols-[2fr_3fr]">
          <section aria-labelledby="ingredients-heading" className={cn(cardClasses, 'p-6')}>
            <h2 id="ingredients-heading" className="font-display text-2xl font-semibold text-ink-900">
              Ingredients
            </h2>
            <p className="mt-1 text-sm text-ink-500">
              As written by the source{recipe.servings !== null ? `, for ${recipe.servings} servings` : ''}.
            </p>
            <ul className="mt-4 divide-y divide-ink-100">
              {recipe.ingredients.map((ln) => (
                <li key={ln.position} className="flex items-start justify-between gap-3 py-2.5">
                  <span className="text-ink-800">
                    {ln.text}
                    {ln.optional && <span className="ml-2 text-xs text-ink-500">(optional)</span>}
                  </span>
                  {!ln.ingredient && (
                    <span className="shrink-0 text-xs text-ink-400" title="Not in our ingredient list, so it isn't used for matching or nutrition">
                      not matched
                    </span>
                  )}
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="instructions-heading" className={cn(cardClasses, 'p-6')}>
            <h2 id="instructions-heading" className="font-display text-2xl font-semibold text-ink-900">
              Instructions
            </h2>
            {recipe.instructions.length === 0 ? (
              <p className="mt-4 text-ink-500">The source doesn't provide instructions for this recipe.</p>
            ) : recipe.instructions.length === 1 ? (
              // One undivided paragraph (the source has no step boundaries): don't present it as "step 1".
              <p className="mt-4 max-w-prose leading-relaxed whitespace-pre-line text-ink-800">{recipe.instructions[0]}</p>
            ) : (
              <ol className="mt-5 space-y-5">
                {recipe.instructions.map((step, i) => (
                  <li key={i} className="flex gap-4">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-herb-800 font-semibold text-white">
                      {i + 1}
                    </span>
                    <p className="flex-1 pt-1 whitespace-pre-line text-ink-800">{step}</p>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>

        <NutritionSection slug={recipe.slug} servings={servings} recipeServings={recipe.servings} onServingsChange={setServings} />

        <aside className="mt-8 rounded-2xl bg-cream-100 p-5 text-sm text-ink-700">
          <p className="font-semibold text-ink-900">Source</p>
          <p className="mt-1">{recipe.source.attribution}</p>
          <p className="mt-1 text-ink-500">
            Licence:{' '}
            {recipe.source.license_url ? (
              <a href={recipe.source.license_url} target="_blank" rel="noopener noreferrer license" className="underline">
                {recipe.source.license}
              </a>
            ) : (
              recipe.source.license
            )}
          </p>
          {recipe.source.url && (
            <a href={recipe.source.url} target="_blank" rel="noopener noreferrer" className="mt-2 inline-block font-semibold text-herb-700 underline">
              View the original recipe
            </a>
          )}
        </aside>
      </Container>
    </>
  )
}

function NutritionSection({
  slug, servings, recipeServings, onServingsChange,
}: { slug: string; servings: number; recipeServings: number | null; onServingsChange: (n: number) => void }) {
  const requested = recipeServings !== null ? servings : undefined
  const { state, reload } = useApi(`nutrition:${slug}:${requested ?? ''}`, (signal) => getRecipeNutrition(slug, requested, signal))
  // Keep showing the last result while a new serving size is calculated, so the panel doesn't flicker.
  const [lastData, setLastData] = useState<RecipeNutrition | null>(null)
  if (state.status === 'success' && state.data !== lastData) setLastData(state.data)
  const data = state.status === 'success' ? state.data : lastData

  return (
    <section aria-labelledby="nutrition-heading" className={cn(cardClasses, 'mt-8 p-6')}>
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h2 id="nutrition-heading" className="font-display text-2xl font-semibold text-ink-900">
          Nutrition
        </h2>
        {recipeServings !== null && <ServingControl value={servings} onChange={onServingsChange} max={50} />}
      </div>

      {state.status === 'loading' && (
        <p role="status" className="mt-4 flex items-center gap-2 text-ink-500">
          <Spinner className="h-4 w-4" /> {lastData ? 'Recalculating…' : 'Calculating nutrition…'}
        </p>
      )}
      {state.status === 'error' && (
        <p className="mt-4 text-paprika-700" role="alert">
          {state.message}{' '}
          <button type="button" onClick={reload} className="font-semibold underline">Try again</button>
        </p>
      )}
      {data && (
        <>
          {data.servings !== null ? (
            <NutritionPanel className="mt-4" nutrients={data.nutrients} field="per_serving" basis={`Per serving (recipe made for ${data.servings})`} />
          ) : (
            <NutritionPanel className="mt-4" nutrients={data.nutrients} field="total" basis="Whole recipe (servings not stated by the source)" />
          )}
          {data.notes.length > 0 && (
            <PreviewNotice title="How these values were calculated" className="mt-5">
              <ul className="list-disc space-y-1 pl-4">
                {data.notes.map((n) => (
                  <li key={n}>{n}</li>
                ))}
              </ul>
            </PreviewNotice>
          )}
          <details className="mt-4 text-sm">
            <summary className="cursor-pointer font-semibold text-herb-700">Ingredient-by-ingredient breakdown</summary>
            <ul className="mt-3 divide-y divide-ink-100">
              {data.lines.map((ln) => (
                <li key={ln.position} className="flex flex-wrap justify-between gap-2 py-2">
                  <span className="text-ink-800">{ln.text}</span>
                  <span className="text-ink-500">
                    {NUTRITION_LINE_LABELS[ln.status] ?? ln.status}
                    {ln.grams !== null && ` · ${ln.grams} g${ln.grams_method === 'mass_unit' ? '' : ' (estimated)'}`}
                    {ln.food && ` · USDA: ${ln.food}`}
                  </span>
                </li>
              ))}
            </ul>
          </details>
        </>
      )}
    </section>
  )
}

function Fact({ icon, label, value }: { icon: IconName; label: string; value: string }) {
  return (
    <div className="rounded-2xl bg-cream-100 p-3 sm:p-4">
      <dt className="flex items-center gap-1.5 text-xs font-semibold text-ink-600 sm:text-sm">
        <Icon name={icon} className="h-4 w-4 text-herb-700" />
        {label}
      </dt>
      <dd className="mt-1 font-display text-xl font-semibold text-ink-900 sm:text-2xl">{value}</dd>
    </div>
  )
}
