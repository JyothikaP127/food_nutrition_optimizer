import type { RecipeNutrition } from '../lib/api'
import { NutritionPanel } from './NutritionPanel'
import { PreviewNotice } from './ui/States'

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

/** A calculated nutrition result: per serving when the recipe states servings, else for the whole recipe. */
export function NutritionDetails({ data, wholeRecipeBasis = 'Whole recipe (servings not stated by the source)' }: {
  data: RecipeNutrition
  wholeRecipeBasis?: string
}) {
  return (
    <>
      {data.servings !== null ? (
        <NutritionPanel className="mt-4" nutrients={data.nutrients} field="per_serving" basis={`Per serving (recipe made for ${data.servings})`} />
      ) : (
        <NutritionPanel className="mt-4" nutrients={data.nutrients} field="total" basis={wholeRecipeBasis} />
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
  )
}
