import { useState, type FormEvent } from 'react'
import { NutritionPanel } from '../components/NutritionPanel'
import { Button } from '../components/ui/Button'
import { Container } from '../components/ui/Container'
import { Icon } from '../components/ui/Icon'
import { PageHeader } from '../components/ui/PageHeader'
import { EmptyState, ErrorState, Spinner } from '../components/ui/States'
import { getFoodNutrition, searchFoods, type ApiNutrient, type FoodSummary } from '../lib/api'
import { NUTRIENTS } from '../lib/nutrients'
import { cardClasses, cn, inputClasses, labelClasses } from '../lib/styles'
import { useApi } from '../lib/useApi'

const SERVING_GRAMS = [100, 50, 150, 200, 250] as const

const MACROS = NUTRIENTS.filter((n) => n.key === 'protein_g' || n.key === 'carbohydrate_g' || n.key === 'fat_g')
// General Atwater factors (kcal per gram), used only to illustrate each macronutrient's share of energy.
const KCAL_PER_GRAM: Record<string, number> = { protein_g: 4, carbohydrate_g: 4, fat_g: 9 }
const STROKE: Record<string, string> = {
  protein_g: 'stroke-herb-500',
  carbohydrate_g: 'stroke-saffron-400',
  fat_g: 'stroke-paprika-300',
}

export default function NutritionExplorerPage() {
  const [draft, setDraft] = useState('')
  const [query, setQuery] = useState('')
  const [selected, setSelected] = useState<FoodSummary | null>(null)
  const [grams, setGrams] = useState<number>(100)

  const search = useApi(query.length >= 2 ? `foods:${query}` : null, (signal) => searchFoods(query, signal))
  const nutrition = useApi(selected ? `food:${selected.id}:${grams}` : null, (signal) =>
    getFoodNutrition(selected ? selected.id : 0, grams, signal),
  )
  const data = nutrition.state.status === 'success' ? nutrition.state.data : null

  function handleSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setQuery(draft.trim())
  }

  return (
    <>
      <title>Nutrition explorer · Food Intelligence</title>
      <PageHeader
        eyebrow="Nutrition"
        icon="chart"
        title="Nutrition explorer"
        description="Look up an ingredient, choose an amount and see its calories and macronutrients from USDA FoodData Central."
      />

      <Container className="space-y-8 py-10 sm:py-12">
        <div className="grid gap-8 lg:grid-cols-[1fr_340px]">
          <section aria-labelledby="breakdown-heading" className={cn(cardClasses, 'p-6')}>
            <form onSubmit={handleSearch} role="search" aria-label="Food search" className="flex flex-col gap-3 sm:flex-row sm:items-end">
              <div className="flex-1">
                <label htmlFor="food-query" className={labelClasses}>
                  Search foods
                </label>
                <input
                  id="food-query"
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  placeholder="e.g. lentils, okra, ghee"
                  maxLength={80}
                  className={cn(inputClasses, 'mt-1.5')}
                />
              </div>
              <Button type="submit" variant="primary" disabled={draft.trim().length < 2}>
                <Icon name="search" className="h-4 w-4" /> Search
              </Button>
            </form>

            {search.state.status === 'loading' && (
              <p role="status" className="mt-4 flex items-center gap-2 text-ink-500">
                <Spinner className="h-4 w-4" /> Searching…
              </p>
            )}
            {search.state.status === 'error' && (
              <p role="alert" className="mt-4 text-paprika-700">
                {search.state.message}
              </p>
            )}
            {search.state.status === 'success' && search.state.data.length === 0 && (
              <p className="mt-4 text-ink-600">No USDA foods match "{query}". Try a simpler word, such as "rice" or "spinach".</p>
            )}
            {search.state.status === 'success' && search.state.data.length > 0 && (
              <p role="status" className="mt-4 text-sm text-ink-600">
                {search.state.data.length} matching USDA food{search.state.data.length === 1 ? '' : 's'}. Choose one to see its values.
              </p>
            )}
            {search.state.status === 'success' && search.state.data.length > 0 && (
              <ul
                className="mt-4 max-h-64 divide-y divide-ink-100 overflow-y-auto rounded-2xl border border-ink-100"
                aria-label="Matching foods"
              >
                {search.state.data.map((f) => (
                  <li key={f.id}>
                    <button
                      type="button"
                      onClick={() => setSelected(f)}
                      aria-pressed={selected?.id === f.id}
                      className={cn(
                        'w-full px-4 py-2.5 text-left text-sm hover:bg-herb-50',
                        selected?.id === f.id && 'bg-herb-50 font-semibold text-herb-800',
                      )}
                    >
                      {f.description}
                      {f.category && <span className="block text-xs font-normal text-ink-500">{f.category}</span>}
                    </button>
                  </li>
                ))}
              </ul>
            )}

            <div className="mt-6 flex flex-wrap items-end justify-between gap-4">
              <div>
                <h2 id="breakdown-heading" className="font-display text-2xl font-semibold text-ink-900">
                  Nutritional breakdown
                </h2>
                <p className="mt-1 text-sm text-ink-500">{selected ? selected.description : 'No food selected'}</p>
              </div>
              <div className="w-full sm:w-44">
                <label htmlFor="serving-size" className={labelClasses}>
                  Amount
                </label>
                <select
                  id="serving-size"
                  value={grams}
                  onChange={(e) => setGrams(Number(e.target.value))}
                  className={cn(inputClasses, 'mt-1.5')}
                >
                  {SERVING_GRAMS.map((g) => (
                    <option key={g} value={g}>
                      {g} g
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {nutrition.state.status === 'error' ? (
              <ErrorState
                className="mt-6 py-8"
                title="Nutrition couldn't be loaded"
                description={nutrition.state.message}
                actions={
                  <Button variant="secondary" onClick={nutrition.reload}>
                    Try again
                  </Button>
                }
              />
            ) : (
              <NutritionPanel className="mt-6" nutrients={data?.nutrients ?? null} basis={`Per ${grams} g`} />
            )}
            {nutrition.state.status === 'loading' && (
              <p role="status" className="mt-3 flex items-center gap-2 text-sm text-ink-500">
                <Spinner className="h-4 w-4" /> Loading values…
              </p>
            )}
            {data && (
              <p className="mt-4 text-xs text-ink-500">
                Source: {data.source}. {data.citation}
                {data.energy_method && data.energy_method !== 'energy_kcal' && ' Energy uses USDA Atwater factors for this food.'}
              </p>
            )}
            {!selected && (
              <EmptyState
                className="mt-6 py-8"
                icon="search"
                title="Search for a food"
                description="Values come from USDA FoodData Central (public domain). Missing values are shown as unavailable, never as zero."
              />
            )}
          </section>

          <EnergySplit nutrients={data?.nutrients ?? null} />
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

function EnergySplit({ nutrients }: { nutrients: ApiNutrient[] | null }) {
  const values = new Map((nutrients ?? []).map((n) => [n.key, n.total]))
  const energy = MACROS.map((m) => {
    const g = values.get(m.key)
    return { ...m, kcal: g === null || g === undefined ? null : g * KCAL_PER_GRAM[m.key] }
  })
  const known = nutrients !== null && energy.every((e) => e.kcal !== null)
  const sum = known ? energy.reduce((acc, e) => acc + (e.kcal ?? 0), 0) : 0
  const shares = known && sum > 0 ? energy.map((e) => ({ ...e, share: (e.kcal ?? 0) / sum })) : null
  const circumference = 2 * Math.PI * 48
  const segments = (shares ?? []).map((s, i, all) => {
    const before = all.slice(0, i).reduce((acc, x) => acc + x.share, 0) * circumference
    return { key: s.key, length: s.share * circumference, offset: before }
  })

  return (
    <section aria-labelledby="energy-heading" className={cn(cardClasses, 'p-6')}>
      <h2 id="energy-heading" className="font-display text-2xl font-semibold text-ink-900">
        Where the calories come from
      </h2>
      <p className="mt-1 text-sm text-ink-500">Approximate share of energy per macronutrient (4/4/9 kcal per gram)</p>
      <div className="relative mx-auto mt-6 h-44 w-44">
        <svg viewBox="0 0 120 120" className="h-full w-full -rotate-90" aria-hidden="true" focusable="false">
          <circle cx="60" cy="60" r="48" fill="none" stroke="var(--color-ink-100)" strokeWidth="16" />
          {segments.map((s) => (
            <circle
              key={s.key}
              cx="60"
              cy="60"
              r="48"
              fill="none"
              strokeWidth="16"
              className={STROKE[s.key]}
              strokeDasharray={`${s.length} ${circumference - s.length}`}
              strokeDashoffset={-s.offset}
            />
          ))}
        </svg>
        <div className="absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className={cn('font-display text-3xl font-semibold', shares ? 'text-ink-900' : 'text-ink-300')}>
            {shares ? Math.round(sum) : '—'}
          </span>
          <span className="text-xs text-ink-500">kcal from macros</span>
        </div>
      </div>
      <ul className="mt-6 space-y-3">
        {energy.map((m) => {
          const share = shares?.find((s) => s.key === m.key)?.share
          return (
            <li key={m.key} className="flex items-center justify-between text-sm">
              <span className="flex items-center gap-2 font-medium text-ink-700">
                <span className={cn('h-3 w-3 rounded-full', m.swatch)} aria-hidden="true" />
                {m.label}
              </span>
              <span className={cn('font-semibold', share === undefined ? 'text-ink-400' : 'text-ink-900')}>
                {share === undefined ? '— %' : `${Math.round(share * 100)} %`}
              </span>
            </li>
          )
        })}
      </ul>
      <p className="mt-5 text-sm text-ink-500">
        {!nutrients
          ? 'The chart fills in once a food is selected.'
          : shares
            ? 'Illustrative split. The calorie figure in the breakdown is the USDA-reported value.'
            : 'Not shown because a macronutrient value is missing for this food.'}
      </p>
    </section>
  )
}
