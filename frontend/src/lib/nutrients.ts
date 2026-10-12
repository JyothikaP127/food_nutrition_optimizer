// Nutrient definitions used by the nutrition layouts.
// These are descriptions only. Actual values come from the nutrition engine (Phase 4).

export type NutrientKey = 'calories' | 'protein' | 'carbohydrates' | 'fat' | 'fiber'

export type Nutrient = {
  key: NutrientKey
  label: string
  unit: 'kcal' | 'g'
  description: string
  /** Tailwind classes for the colour swatch shown next to the nutrient. */
  swatch: string
}

export const NUTRIENTS: Nutrient[] = [
  {
    key: 'calories',
    label: 'Calories',
    unit: 'kcal',
    description: 'The energy a food provides.',
    swatch: 'bg-paprika-500',
  },
  {
    key: 'protein',
    label: 'Protein',
    unit: 'g',
    description: 'Builds and repairs tissue. About 4 kcal per gram.',
    swatch: 'bg-herb-500',
  },
  {
    key: 'carbohydrates',
    label: 'Carbohydrates',
    unit: 'g',
    description: "The body's main energy source. About 4 kcal per gram.",
    swatch: 'bg-saffron-400',
  },
  {
    key: 'fat',
    label: 'Fat',
    unit: 'g',
    description: 'Concentrated energy and helps absorb some vitamins. About 9 kcal per gram.',
    swatch: 'bg-paprika-300',
  },
  {
    key: 'fiber',
    label: 'Fiber',
    unit: 'g',
    description: 'Supports digestion and helps you feel full.',
    swatch: 'bg-herb-300',
  },
]

/** Nutrient values; `null` means "not available yet". */
export type NutrientValues = Record<NutrientKey, number | null>

export const NO_NUTRIENT_VALUES: NutrientValues = {
  calories: null,
  protein: null,
  carbohydrates: null,
  fat: null,
  fiber: null,
}
