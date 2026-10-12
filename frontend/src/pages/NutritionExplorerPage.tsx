import { useState } from 'react'
import { NutritionPanel } from '../components/NutritionPanel'
import { ButtonLink } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { PageHeader } from '../components/ui/PageHeader'
import { EmptyState } from '../components/ui/States'
import { NO_NUTRIENT_VALUES, NUTRIENTS } from '../lib/nutrients'
import { cardClasses, cn, inputClasses, labelClasses } from '../lib/styles'

const SERVING_SIZES = [
  { value: '100g', label: '100 g', basis: 'Per 100 g' },
  { value: '50g', label: '50 g', basis: 'Per 50 g' },
  { value: '150g', label: '150 g', basis: 'Per 150 g' },
  { value: '200g', label: '200 g', basis: 'Per 200 g' },
  { value: 'serving', label: '1 recipe serving', basis: 'Per recipe serving' },
] as const

const MACROS = NUTRIENTS.filter((n) => n.key === 'protein' || n.key === 'carbohydrates' || n.key === 'fat')

export default function NutritionExplorerPage() {
  const [servingSize, setServingSize] = useState<string>(SERVING_SIZES[0].value)
  const serving = SERVING_SIZES.find((s) => s.value === servingSize) ?? SERVING_SIZES[0]

  return (
    <>
      <title>Nutrition explorer · Food Intelligence</title>
      <PageHeader
        eyebrow="Nutrition"
        icon="chart"
        title="Nutrition explorer"
        description="See calories and macronutrients side by side, compare serving sizes and understand what each number means."
      />

      <Container className="space-y-8 py-10 sm:py-12">
        <div className="grid gap-8 lg:grid-cols-[1fr_340px]">
          {/* Breakdown */}
          <section aria-labelledby="breakdown-heading" className={cn(cardClasses, 'p-6')}>
            <div className="flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 id="breakdown-heading" className="font-display text-2xl font-semibold text-ink-900">
                  Nutritional breakdown
                </h2>
                <p className="mt-1 text-sm text-ink-500">No food or recipe selected</p>
              </div>
              <div className="w-full sm:w-56">
                <label htmlFor="serving-size" className={labelClasses}>
                  Serving size
                </label>
                <select
                  id="serving-size"
                  value={servingSize}
                  onChange={(event) => setServingSize(event.target.value)}
                  className={cn(inputClasses, 'mt-1.5')}
                >
                  {SERVING_SIZES.map((size) => (
                    <option key={size.value} value={size.value}>
                      {size.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <NutritionPanel className="mt-6" values={NO_NUTRIENT_VALUES} basis={serving.basis} />

            <EmptyState
              className="mt-6 py-8"
              icon="search"
              title="No food selected yet"
              description="Looking up foods and recipes arrives with the nutrition engine in Phase 4. Until then, values stay empty instead of showing estimates."
              actions={
                <ButtonLink to="/recipes" variant="secondary">
                  Browse recipe search
                </ButtonLink>
              }
            />
          </section>

          {/* Energy split */}
          <section aria-labelledby="energy-heading" className={cn(cardClasses, 'p-6')}>
            <h2 id="energy-heading" className="font-display text-2xl font-semibold text-ink-900">
              Where the calories come from
            </h2>
            <p className="mt-1 text-sm text-ink-500">Share of energy from each macronutrient</p>
            <div className="relative mx-auto mt-6 h-44 w-44">
              <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90" aria-hidden="true" focusable="false">
                <circle cx="60" cy="60" r="48" fill="none" stroke="var(--color-ink-100)" strokeWidth="16" />
              </svg>
              <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
                <span className="font-display text-3xl font-semibold text-ink-300">—</span>
                <span className="text-xs text-ink-500">kcal</span>
              </div>
            </div>
            <ul className="mt-6 space-y-3">
              {MACROS.map((macro) => (
                <li key={macro.key} className="flex items-center justify-between text-sm">
                  <span className="flex items-center gap-2 font-medium text-ink-700">
                    <span className={cn('h-3 w-3 rounded-full', macro.swatch)} aria-hidden="true" />
                    {macro.label}
                  </span>
                  <span className="font-semibold text-ink-400">— %</span>
                </li>
              ))}
            </ul>
            <p className="mt-5 text-sm text-ink-500">The chart fills in once a food or recipe is selected.</p>
          </section>
        </div>

        {/* Understanding the numbers */}
        <section aria-labelledby="understanding-heading">
          <h2 id="understanding-heading" className="font-display text-3xl font-semibold tracking-tight text-ink-900">
            Understanding the numbers
          </h2>
          <ul className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-5">
            {NUTRIENTS.map((nutrient) => (
              <li key={nutrient.key} className={cn(cardClasses, 'p-5')}>
                <span className={cn('block h-1.5 w-10 rounded-full', nutrient.swatch)} aria-hidden="true" />
                <h3 className="mt-4 font-bold text-ink-900">{nutrient.label}</h3>
                <p className="text-xs font-semibold tracking-wide text-ink-500 uppercase">Measured in {nutrient.unit}</p>
                <p className="mt-2 text-sm text-ink-600">{nutrient.description}</p>
              </li>
            ))}
          </ul>
        </section>

        {/* Serving sizes */}
        <section aria-labelledby="servings-heading" className="rounded-3xl bg-herb-50 p-6 sm:p-8">
          <div className="flex items-start gap-4">
            <span className="hidden h-12 w-12 shrink-0 items-center justify-center rounded-2xl bg-white text-herb-700 sm:flex">
              <Icon name="scale" className="h-6 w-6" />
            </span>
            <div>
              <h2 id="servings-heading" className="font-display text-2xl font-semibold text-ink-900">
                About serving sizes
              </h2>
              <div className="mt-4 grid gap-6 md:grid-cols-2">
                <div>
                  <h3 className="font-bold text-ink-900">Per 100 g</h3>
                  <p className="mt-1 text-ink-700">
                    A fixed weight makes it easy to compare different foods fairly, whatever their usual portion
                    size.
                  </p>
                </div>
                <div>
                  <h3 className="font-bold text-ink-900">Per recipe serving</h3>
                  <p className="mt-1 text-ink-700">
                    The recipe's total nutrition divided by its number of servings: what you actually eat on one
                    plate.
                  </p>
                </div>
              </div>
            </div>
          </div>
        </section>
      </Container>
    </>
  )
}
