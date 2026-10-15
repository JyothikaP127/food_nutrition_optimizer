import { Link, useParams } from 'react-router'
import { NutritionDetails } from '../components/NutritionDetails'
import { Fact } from '../components/RecipeFact'
import { Button, ButtonLink } from '../components/ui/Button'
import { Chip } from '../components/ui/Chip'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { EmptyState, ErrorState, PageLoader } from '../components/ui/States'
import { getMealDbRecipe, type ExternalRecipeDetail } from '../lib/api'
import { cardClasses, cn } from '../lib/styles'
import { useApi } from '../lib/useApi'

/** A recipe from TheMealDB, fetched live (nothing is stored), credited and linked back as its terms ask. */
export default function ExternalRecipePage() {
  const { mealId = '' } = useParams()
  const { state, reload } = useApi(`mealdb-recipe:${mealId}`, (signal) => getMealDbRecipe(mealId, signal))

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
            description="TheMealDB has no recipe with this number."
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
  return <ExternalRecipeView recipe={state.data} />
}

function ExternalRecipeView({ recipe }: { recipe: ExternalRecipeDetail }) {
  return (
    <>
      <title>{`${recipe.title} · Food Intelligence`}</title>
      <Container className="py-8 sm:py-10">
        <Link to="/recipes" className="inline-flex items-center gap-1.5 text-sm font-semibold text-herb-700 hover:underline">
          <Icon name="arrowLeft" className="h-4 w-4" />
          Back to recipe search
        </Link>

        <header className="mt-6 grid gap-6 md:grid-cols-[3fr_2fr] md:items-start">
          <div>
            <div className="flex flex-wrap gap-2">
              <Chip>From TheMealDB</Chip>
              {recipe.area && <Chip tone="accent">{recipe.area}</Chip>}
              {recipe.category && <Chip>{recipe.category}</Chip>}
            </div>
            <h1 className="mt-4 font-display text-4xl font-semibold tracking-tight text-ink-900 sm:text-5xl">{recipe.title}</h1>
            <p className="mt-3 text-ink-600">
              An existing recipe from TheMealDB, an international recipe database. Times and servings aren't provided
              by this source.
            </p>
            <div className="mt-4 flex flex-wrap gap-3">
              <a href={recipe.provider_url} target="_blank" rel="noopener noreferrer" className="font-semibold text-herb-700 underline">
                View on TheMealDB
              </a>
              {recipe.source_url && (
                <a href={recipe.source_url} target="_blank" rel="noopener noreferrer" className="font-semibold text-herb-700 underline">
                  Original source
                </a>
              )}
              {recipe.youtube_url && (
                <a href={recipe.youtube_url} target="_blank" rel="noopener noreferrer" className="font-semibold text-herb-700 underline">
                  Video
                </a>
              )}
            </div>
            <dl className="mt-6 grid max-w-xl grid-cols-3 gap-3">
              <Fact icon="basket" label="Ingredients" value={String(recipe.ingredients.length)} />
              <Fact icon="utensils" label="Steps" value={String(recipe.instructions.length || '—')} />
              <Fact icon="users" label="Servings" value="—" />
            </dl>
          </div>
          {recipe.image_url && (
            <img src={recipe.image_url} alt={recipe.title} width={600} height={600} className="aspect-square w-full rounded-3xl object-cover" />
          )}
        </header>

        <div className="mt-10 grid gap-8 lg:grid-cols-[2fr_3fr]">
          <section aria-labelledby="ingredients-heading" className={cn(cardClasses, 'p-6')}>
            <h2 id="ingredients-heading" className="font-display text-2xl font-semibold text-ink-900">
              Ingredients
            </h2>
            <ul className="mt-4 divide-y divide-ink-100">
              {recipe.ingredients.map((ln) => (
                <li key={ln.position} className="flex items-start justify-between gap-3 py-2.5">
                  <span className="text-ink-800">
                    {ln.measure && <span className="font-semibold">{ln.measure} </span>}
                    {ln.name}
                  </span>
                  {!ln.ingredient && (
                    <span className="shrink-0 text-xs text-ink-400" title="Not in our ingredient list, so it isn't used for nutrition">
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
              <p className="mt-4 text-ink-500">TheMealDB doesn't provide instructions for this recipe.</p>
            ) : (
              <ol className="mt-5 space-y-5">
                {recipe.instructions.map((step, i) => (
                  <li key={i} className="flex gap-4">
                    <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-herb-800 font-semibold text-white">
                      {i + 1}
                    </span>
                    <p className="flex-1 pt-1 text-ink-800">{step}</p>
                  </li>
                ))}
              </ol>
            )}
          </section>
        </div>

        <section aria-labelledby="nutrition-heading" className={cn(cardClasses, 'mt-8 p-6')}>
          <h2 id="nutrition-heading" className="font-display text-2xl font-semibold text-ink-900">
            Nutrition
          </h2>
          {recipe.nutrition ? (
            <NutritionDetails data={recipe.nutrition} wholeRecipeBasis="Whole recipe (TheMealDB doesn't state servings)" />
          ) : (
            <p className="mt-4 text-ink-500">Nutrition couldn't be calculated for this recipe right now.</p>
          )}
        </section>

        <aside className="mt-8 rounded-2xl bg-cream-100 p-5 text-sm text-ink-700">
          <p className="font-semibold text-ink-900">Source</p>
          <p className="mt-1">
            Recipe data and imagery:{' '}
            <a href="https://www.themealdb.com/" target="_blank" rel="noopener noreferrer" className="underline">
              TheMealDB
            </a>
            . Shown as provided; ingredient quantities were parsed by Food Intelligence to estimate nutrition.
          </p>
        </aside>
      </Container>
    </>
  )
}
