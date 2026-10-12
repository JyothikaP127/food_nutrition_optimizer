import { NUTRIENTS, type NutrientValues } from '../lib/nutrients'
import { cn } from '../lib/styles'

type NutritionPanelProps = {
  values: NutrientValues
  /** e.g. "Per serving" or "Per 100 g". */
  basis: string
  className?: string
}

/**
 * Calories + macronutrient cards. A `null` value renders as "—" with a
 * "Not available yet" note, so missing data is never shown as a number.
 */
export function NutritionPanel({ values, basis, className }: NutritionPanelProps) {
  return (
    <div className={className}>
      <p className="text-sm font-semibold text-ink-600">{basis}</p>
      <dl className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-5">
        {NUTRIENTS.map((nutrient) => {
          const value = values[nutrient.key]
          return (
            <div
              key={nutrient.key}
              className={cn(
                'rounded-2xl border border-ink-100 bg-cream-50 p-4',
                nutrient.key === 'calories' && 'col-span-2 sm:col-span-1',
              )}
            >
              <dt className="flex items-center gap-2 text-sm font-medium text-ink-600">
                <span className={cn('h-2.5 w-2.5 rounded-full', nutrient.swatch)} aria-hidden="true" />
                {nutrient.label}
              </dt>
              <dd className="mt-2">
                {value === null ? (
                  <>
                    <span className="font-display text-3xl font-semibold text-ink-300" aria-hidden="true">
                      —
                    </span>
                    <span className="block text-xs text-ink-500">Not available yet</span>
                  </>
                ) : (
                  <span className="font-display text-3xl font-semibold text-ink-900">
                    {value}
                    <span className="ml-1 text-base font-medium text-ink-500">{nutrient.unit}</span>
                  </span>
                )}
              </dd>
            </div>
          )
        })}
      </dl>
    </div>
  )
}
