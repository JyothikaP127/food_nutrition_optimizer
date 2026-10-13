// API response fixtures shaped exactly like the backend contracts (app/api/schemas.py).
// These are TEST DATA only: titles are prefixed "Fixture" and never appear in the app.
import type { ApiNutrient, FoodNutrition, RecipeDetail, RecipeNutrition, RecipeSearchResponse, RecipeSummary } from '../lib/api'

export function recipeSummary(overrides: Partial<RecipeSummary> = {}): RecipeSummary {
  return {
    slug: 'fixture-tomato-rice',
    title: 'Fixture tomato rice',
    cuisine: 'South Indian',
    course: 'Lunch',
    total_minutes: 30,
    servings: 4,
    matched_ingredients: ['onion'],
    missing_ingredients: ['tomato'],
    unrecognized_lines: 2,
    coverage: 0.5,
    assumed_staples: ['salt', 'water'],
    ...overrides,
  }
}

export function searchResponse(overrides: Partial<RecipeSearchResponse> = {}): RecipeSearchResponse {
  return {
    query_ingredients: ['onion'],
    unrecognized_terms: [],
    total: 1,
    limit: 12,
    offset: 0,
    results: [recipeSummary()],
    public_recipe_count: 10,
    ...overrides,
  }
}

export const FILTERS = {
  cuisines: [{ value: 'South Indian', label: 'South Indian', count: 6 }],
  courses: [{ value: 'Lunch', label: 'Lunch', count: 4 }],
  diets: [{ value: 'vegetarian', label: 'Vegetarian', count: 5 }],
}

export function recipeDetail(slug: string, overrides: Partial<RecipeDetail> = {}): RecipeDetail {
  return {
    slug,
    title: `Fixture recipe ${slug}`,
    description: null,
    cuisine: 'South Indian',
    course: 'Lunch',
    servings: 4,
    prep_minutes: 10,
    cook_minutes: 20,
    total_minutes: 30,
    diet_tags: ['Vegetarian'],
    ingredients: [
      { position: 1, text: '1 cup Rice', quantity: 1, quantity_max: null, unit: 'cup', name: 'Rice', preparation: null, optional: false, ingredient: 'white rice' },
      { position: 2, text: '2 Mystery leaves', quantity: 2, quantity_max: null, unit: null, name: 'Mystery leaves', preparation: null, optional: false, ingredient: null },
    ],
    instructions: ['Fixture step one.', 'Fixture step two.'],
    source: { name: 'Fixture source', url: 'https://example.org/fixture', attribution: 'Fixture attribution', license: 'Fixture licence', license_url: 'https://example.org/licence' },
    ...overrides,
  }
}

const NUTRIENT_LABELS: [ApiNutrient['key'], string, string][] = [
  ['energy_kcal', 'Calories', 'kcal'],
  ['protein_g', 'Protein', 'g'],
  ['carbohydrate_g', 'Carbohydrates', 'g'],
  ['fat_g', 'Fat', 'g'],
  ['fiber_g', 'Fiber', 'g'],
]

export function nutrients(values: Partial<Record<ApiNutrient['key'], number | null>>, extra: Partial<ApiNutrient> = {}): ApiNutrient[] {
  return NUTRIENT_LABELS.map(([key, label, unit]) => {
    const v = values[key] ?? null
    // Like the backend: a nutrient with no known value is always 'unavailable' (never partial/estimated).
    if (v === null) return { key, label, unit, total: null, per_serving: null, status: 'unavailable', coverage: 0, estimated: false }
    return { key, label, unit, total: v, per_serving: v, status: 'complete', coverage: 1, estimated: false, ...extra }
  })
}

export function recipeNutrition(slug: string, servings: number, overrides: Partial<RecipeNutrition> = {}): RecipeNutrition {
  return {
    slug,
    recipe_servings: 4,
    servings,
    nutrients: nutrients({ energy_kcal: 180, protein_g: 4.2 }, { status: 'partial', coverage: 0.5, estimated: true }),
    lines: [
      { position: 1, text: '1 cup Rice', grams: 185, grams_method: 'fdc_portion', basis: 'USDA portion: 1 cup = 185 g', food: 'Rice, white, long grain, unenriched, raw', status: 'ok' },
    ],
    sources: ['usda_fdc_foundation'],
    notes: ['Values are calculated from USDA FoodData Central for ingredients with a verified food match.'],
    ...overrides,
  }
}

export function foodNutrition(grams: number): FoodNutrition {
  const scale = grams / 100
  return {
    id: 7242,
    description: 'Lentils, pink or red, raw',
    grams,
    source: 'USDA FoodData Central: SR Legacy',
    citation: 'U.S. Department of Agriculture, Agricultural Research Service. FoodData Central, 2019. fdc.nal.usda.gov.',
    energy_method: 'energy_kcal',
    nutrients: nutrients({ energy_kcal: Math.round(358 * scale), protein_g: 24 * scale, carbohydrate_g: 63.1 * scale, fat_g: 2.2 * scale, fiber_g: null }),
  }
}
