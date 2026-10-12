import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { NutritionPanel } from '../components/NutritionPanel'
import { RecipeImagePlaceholder } from '../components/illustrations'
import { ServingControl } from '../components/ServingControl'
import { ButtonLink } from '../components/ui/Button'
import { Chip } from '../components/ui/Chip'
import { Container } from '../components/ui/Container'
import { Icon, type IconName } from '../components/ui/Icon'
import { EmptyState, PreviewNotice } from '../components/ui/States'
import { NO_NUTRIENT_VALUES } from '../lib/nutrients'
import { LAYOUT_EXAMPLE_ID } from '../lib/recipeSearch'
import { cardClasses, cn } from '../lib/styles'

const PLACEHOLDER_INGREDIENT_ROWS = 6
const PLACEHOLDER_STEPS = 4

export default function RecipeDetailsPage() {
  const { recipeId } = useParams()

  if (recipeId !== LAYOUT_EXAMPLE_ID) {
    return (
      <Container className="py-16">
        <title>Recipe not found · Food Intelligence</title>
        <EmptyState
          icon="utensils"
          title="Recipe not found"
          description="We couldn't find this recipe. The recipe collection hasn't been added yet, so recipe links won't work until recipe search is connected."
          actions={
            <>
              <ButtonLink to="/recipes" variant="primary">
                Find recipes
              </ButtonLink>
              <ButtonLink to={`/recipes/${LAYOUT_EXAMPLE_ID}`} variant="secondary">
                View the recipe page layout
              </ButtonLink>
            </>
          }
        />
      </Container>
    )
  }

  return <RecipeLayoutExample />
}

function RecipeLayoutExample() {
  const [servings, setServings] = useState(2)

  return (
    <>
      <title>Recipe page layout · Food Intelligence</title>
      <Container className="py-8 sm:py-10">
        <Link
          to="/recipes"
          className="inline-flex items-center gap-1.5 text-sm font-semibold text-herb-700 hover:underline"
        >
          <Icon name="arrowLeft" className="h-4 w-4" />
          Back to recipe search
        </Link>

        <PreviewNotice title="Layout example: no real recipe data" className="mt-5">
          This page shows where recipe details will appear once the recipe collection is connected (Phase 3)
          and nutrition is calculated (Phase 4). Names, quantities, steps and nutrition values are intentionally
          left blank rather than invented.
        </PreviewNotice>

        {/* Overview */}
        <div className="mt-8 grid gap-8 lg:grid-cols-2 lg:items-center">
          <RecipeImagePlaceholder className="aspect-[4/3] rounded-3xl" label="Recipe photo" />
          <div>
            <div className="flex flex-wrap gap-2">
              <Chip tone="accent">Cuisine</Chip>
              <Chip>Dietary tag</Chip>
            </div>
            <h1 className="mt-4 font-display text-4xl font-semibold tracking-tight text-ink-900 sm:text-5xl">
              Recipe title
            </h1>
            <p className="mt-3 text-lg text-ink-600">
              A short description of the dish will appear here, such as its flavour, texture and when it's best
              enjoyed.
            </p>
            <dl className="mt-6 grid grid-cols-3 gap-3">
              <Fact icon="clock" label="Prep time" value="— min" />
              <Fact icon="flame" label="Cook time" value="— min" />
              <Fact icon="users" label="Servings" value={String(servings)} />
            </dl>
          </div>
        </div>

        {/* Ingredients + instructions */}
        <div className="mt-12 grid gap-8 lg:grid-cols-[2fr_3fr]">
          <section aria-labelledby="ingredients-heading" className={cn(cardClasses, 'p-6')}>
            <div className="flex flex-wrap items-center justify-between gap-4">
              <h2 id="ingredients-heading" className="font-display text-2xl font-semibold text-ink-900">
                Ingredients
              </h2>
              <ServingControl value={servings} onChange={setServings} />
            </div>
            <p className="mt-2 text-sm text-ink-500">
              Quantities for {servings} {servings === 1 ? 'serving' : 'servings'}. They will scale automatically
              when recipe data is available.
            </p>
            <ul className="mt-5 divide-y divide-ink-100">
              {Array.from({ length: PLACEHOLDER_INGREDIENT_ROWS }, (_, i) => (
                <li key={i} className="flex items-center justify-between gap-4 py-3">
                  <span className="flex items-center gap-3">
                    <span className="h-2 w-2 rounded-full bg-herb-300" aria-hidden="true" />
                    <span className="text-ink-500">Ingredient {i + 1}</span>
                  </span>
                  <span className="font-medium text-ink-400 tabular-nums">— g</span>
                </li>
              ))}
            </ul>
          </section>

          <section aria-labelledby="instructions-heading" className={cn(cardClasses, 'p-6')}>
            <h2 id="instructions-heading" className="font-display text-2xl font-semibold text-ink-900">
              Instructions
            </h2>
            <ol className="mt-5 space-y-5">
              {Array.from({ length: PLACEHOLDER_STEPS }, (_, i) => (
                <li key={i} className="flex gap-4">
                  <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-herb-800 font-semibold text-white">
                    {i + 1}
                  </span>
                  <div className="flex-1 pt-1">
                    <p className="text-ink-500">Step {i + 1} instructions will appear here.</p>
                    <div className="mt-2 h-2.5 w-11/12 rounded-full bg-ink-100" aria-hidden="true" />
                    <div className="mt-2 h-2.5 w-2/3 rounded-full bg-ink-100" aria-hidden="true" />
                  </div>
                </li>
              ))}
            </ol>
          </section>
        </div>

        {/* Nutrition */}
        <section aria-labelledby="nutrition-heading" className={cn(cardClasses, 'mt-8 p-6')}>
          <div className="flex flex-wrap items-end justify-between gap-2">
            <h2 id="nutrition-heading" className="font-display text-2xl font-semibold text-ink-900">
              Nutrition
            </h2>
            <Link to="/nutrition" className="text-sm font-semibold text-herb-700 hover:underline">
              What do these numbers mean?
            </Link>
          </div>
          <NutritionPanel className="mt-4" values={NO_NUTRIENT_VALUES} basis="Per serving" />
          <p className="mt-4 text-sm text-ink-500">
            Nutrition values will be calculated from verified ingredient data in Phase 4.
          </p>
        </section>
      </Container>
    </>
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
