import type { ApiNutrient } from '../lib/api'
import { NUTRIENTS } from '../lib/nutrients'
import { cn } from '../lib/styles'

type NutritionPanelProps = {
  /** null = nothing selected / not loaded: every value shows "—". */
  nutrients: ApiNutrient[] | null
  /** Which value to show from each nutrient. */
  field?: 'total' | 'per_serving'
  /** e.g. "Per serving" or "Per 100 g". */
  basis: string
  className?: string
}

function StatusNote({ n }: { n: ApiNutrient }) {
  if (n.status === 'unavailable') return <span className="block text-xs text-ink-500">Not available</span>
  return (
    <span className="mt-1 flex flex-wrap gap-1">
      {n.status === 'partial' && (
        <span
          className="rounded-full bg-saffron-100 px-2 py-0.5 text-xs font-semibold text-saffron-800"
          title="Some ingredients couldn't be quantified or matched, so this is a lower bound."
        >
          Partial · {Math.round(n.coverage * 100)}% of ingredients
        </span>
      )}
      {n.status === 'complete' && (
        <span className="rounded-full bg-herb-100 px-2 py-0.5 text-xs font-semibold text-herb-800">Complete</span>
      )}
      {n.estimated && (
        <span
          className="rounded-full bg-cream-200 px-2 py-0.5 text-xs font-semibold text-ink-700"
          title="Household measures (cup, tbsp, tsp) were converted to grams with USDA portion weights."
        >
          Estimated
        </span>
      )}
    </span>
  )
}

/**
 * Calories + macronutrient cards. Missing values render as "—" with "Not available"; partial and
 * estimated values are labelled, so they're never shown as if they were complete.
 */
export function NutritionPanel({ nutrients, field = 'total', basis, className }: NutritionPanelProps) {
  const byKey = new Map((nutrients ?? []).map((n) => [n.key, n]))
  return (
    <div className={className}>
      <p className="text-sm font-semibold text-ink-600">{basis}</p>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {NUTRIENTS.map((nutrient) => {
          const n = byKey.get(nutrient.key)
          const value = n ? n[field] : null
          return (
            <div
              key={nutrient.key}
              className={cn(
                'rounded-2xl border border-ink-100 bg-cream-50 p-4',
                nutrient.key === 'energy_kcal' && 'col-span-2 sm:col-span-1',
              )}
            >
              <dt className="flex items-center gap-2 text-sm font-medium text-ink-600">
                <span className={cn('h-2.5 w-2.5 rounded-full', nutrient.swatch)} aria-hidden="true" />
                {nutrient.label}
              </dt>
              <dd className="mt-2">
                {value === null || value === undefined ? (
                  <>
                    <span className="font-display text-3xl font-semibold text-ink-300" aria-hidden="true">
                      —
                    </span>
                    {n ? <StatusNote n={n} /> : <span className="block text-xs text-ink-500">Not available</span>}
                  </>
                ) : (
                  <>
                    <span className="font-display text-3xl font-semibold text-ink-900">
                      {n?.status === 'partial' && <span className="text-xl text-ink-500">≥</span>}
                      {value.toLocaleString(undefined, { maximumFractionDigits: 1 })}
                      <span className="ml-1 text-base font-medium text-ink-500">{nutrient.unit}</span>
                    </span>
                    {n && <StatusNote n={n} />}
                  </>
                )}
              </dd>
            </div>
          )
        })}
      </dl>
    </div>
  )
}
