// Nutrient definitions used by the nutrition layouts (labels, descriptions, colours).
// Values come from the API (USDA FoodData Central via /api/foods and /api/recipes/.../nutrition).
import type { ApiNutrient } from './api'

export type NutrientKey = ApiNutrient['key']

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
    key: 'energy_kcal',
    label: 'Calories',
    unit: 'kcal',
    description: 'The energy a food provides.',
    swatch: 'bg-paprika-500',
  },
  {
    key: 'protein_g',
    label: 'Protein',
    unit: 'g',
    description: 'Builds and repairs tissue. About 4 kcal per gram.',
    swatch: 'bg-herb-500',
  },
  {
    key: 'carbohydrate_g',
    label: 'Carbohydrates',
    unit: 'g',
    description: "The body's main energy source. About 4 kcal per gram.",
    swatch: 'bg-saffron-400',
  },
  {
    key: 'fat_g',
    label: 'Fat',
    unit: 'g',
    description: 'Concentrated energy and helps absorb some vitamins. About 9 kcal per gram.',
    swatch: 'bg-paprika-300',
  },
  {
    key: 'fiber_g',
    label: 'Fiber',
    unit: 'g',
    description: 'Supports digestion and helps you feel full.',
    swatch: 'bg-herb-300',
  },
]
