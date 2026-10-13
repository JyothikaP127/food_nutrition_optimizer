// Centralised client for the Food Intelligence API.
//
// Base URL:
// - Empty (default): requests go to the same origin, e.g. "/api/health".
//   In development the Vite proxy forwards them to FastAPI; in production a
//   reverse proxy (e.g. Nginx) should route /api to the backend.
// - Set VITE_API_BASE_URL when the API lives on a different host,
//   e.g. "https://api.example.com".
const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL ?? '').replace(/\/$/, '')

type QueryValue = string | number | undefined | null | readonly (string | number)[]

/** Error with a message that is safe to show to users. */
export class ApiError extends Error {
  readonly status: number

  constructor(status: number, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
  }
}

function buildUrl(path: string, query?: Record<string, QueryValue>): string {
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value === undefined || value === null || value === '') continue
    if (Array.isArray(value)) value.forEach((v) => params.append(key, String(v)))
    else params.append(key, String(value))
  }
  const qs = params.toString()
  return `${API_BASE_URL}${path}${qs ? `?${qs}` : ''}`
}

async function apiGet<T>(path: string, query?: Record<string, QueryValue>, signal?: AbortSignal): Promise<T> {
  let response: Response
  try {
    response = await fetch(buildUrl(path, query), { signal, headers: { Accept: 'application/json' } })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, "Can't reach the Food Intelligence service. Check your connection and try again.")
  }
  if (!response.ok) {
    let message = `The service responded with an error (HTTP ${response.status}).`
    if (response.status === 404) message = 'Not found.'
    else if (response.status === 422) message = 'Some search values are invalid. Please adjust them and try again.'
    else if (response.status === 429) message = 'Too many requests in a short time. Please wait a moment and try again.'
    else if (response.status >= 500) message = 'The service is temporarily unavailable. Please try again shortly.'
    throw new ApiError(response.status, message)
  }
  return response.json() as Promise<T>
}

export function isAbortError(error: unknown): boolean {
  return error instanceof DOMException && error.name === 'AbortError'
}

// --- Health ------------------------------------------------------------------------------------

export type HealthResponse = {
  status: string
  service: string
  version: string
  environment: string
}

export function getHealth(signal?: AbortSignal): Promise<HealthResponse> {
  return apiGet('/api/health', undefined, signal)
}

// --- Ingredients and foods -------------------------------------------------------------------

export type IngredientSuggestion = { name: string; matched_term: string; has_verified_nutrition: boolean }

export function suggestIngredients(q: string, signal?: AbortSignal): Promise<IngredientSuggestion[]> {
  return apiGet('/api/ingredients', { q, limit: 8 }, signal)
}

export type NutrientStatus = 'complete' | 'partial' | 'unavailable'

export type ApiNutrient = {
  key: 'energy_kcal' | 'protein_g' | 'carbohydrate_g' | 'fat_g' | 'fiber_g'
  label: string
  unit: string
  total: number | null
  per_serving: number | null
  status: NutrientStatus
  coverage: number
  estimated: boolean
}

export type FoodSummary = { id: number; description: string; category: string | null; source: string }

export type FoodNutrition = {
  id: number
  description: string
  grams: number
  source: string
  citation: string
  energy_method: string | null
  nutrients: ApiNutrient[]
}

export function searchFoods(q: string, signal?: AbortSignal): Promise<FoodSummary[]> {
  return apiGet('/api/foods/search', { q, limit: 15 }, signal)
}

export function getFoodNutrition(id: number, grams: number, signal?: AbortSignal): Promise<FoodNutrition> {
  return apiGet(`/api/foods/${id}/nutrition`, { grams }, signal)
}

// --- Recipes -----------------------------------------------------------------------------------

export type RecipeSummary = {
  slug: string
  title: string
  cuisine: string | null
  course: string | null
  total_minutes: number | null
  servings: number | null
  matched_ingredients: string[]
  missing_ingredients: string[]
  unrecognized_lines: number
  coverage: number
  /** Pantry staples in the recipe (e.g. water, salt): assumed available, never counted as missing. */
  assumed_staples: string[]
}

export type RecipeSearchResponse = {
  query_ingredients: string[]
  unrecognized_terms: string[]
  total: number
  limit: number
  offset: number
  results: RecipeSummary[]
  public_recipe_count: number
}

export type RecipeSearchParams = {
  ingredients: string[]
  cuisine?: string
  diets?: string[]
  maxMinutes?: number
  limit?: number
  offset?: number
}

export function searchRecipes(p: RecipeSearchParams, signal?: AbortSignal): Promise<RecipeSearchResponse> {
  return apiGet(
    '/api/recipes/search',
    { ingredient: p.ingredients, cuisine: p.cuisine, diet: p.diets, max_minutes: p.maxMinutes, limit: p.limit, offset: p.offset },
    signal,
  )
}

export type FilterOption = { value: string; label: string; count: number }
export type RecipeFilters = { cuisines: FilterOption[]; courses: FilterOption[]; diets: FilterOption[] }

export function getRecipeFilters(signal?: AbortSignal): Promise<RecipeFilters> {
  return apiGet('/api/recipes/filters', undefined, signal)
}

export type RecipeDetail = {
  slug: string
  title: string
  description: string | null
  cuisine: string | null
  course: string | null
  servings: number | null
  prep_minutes: number | null
  cook_minutes: number | null
  total_minutes: number | null
  diet_tags: string[]
  ingredients: {
    position: number
    text: string
    quantity: number | null
    quantity_max: number | null
    unit: string | null
    name: string | null
    preparation: string | null
    optional: boolean
    ingredient: string | null
  }[]
  instructions: string[]
  source: { name: string; url: string | null; attribution: string; license: string }
}

export type RecipeNutrition = {
  slug: string
  recipe_servings: number | null
  servings: number | null
  nutrients: ApiNutrient[]
  lines: {
    position: number
    text: string
    grams: number | null
    grams_method: 'mass_unit' | 'fdc_portion' | 'fdc_portion_scaled' | null
    basis: string | null // how the grams were obtained, e.g. "USDA portion: 1 clove = 3 g"
    food: string | null
    status: string
  }[]
  sources: string[]
  notes: string[]
}

export function getRecipe(slug: string, signal?: AbortSignal): Promise<RecipeDetail> {
  return apiGet(`/api/recipes/${encodeURIComponent(slug)}`, undefined, signal)
}

export function getRecipeNutrition(slug: string, servings: number | undefined, signal?: AbortSignal): Promise<RecipeNutrition> {
  return apiGet(`/api/recipes/${encodeURIComponent(slug)}/nutrition`, { servings }, signal)
}
