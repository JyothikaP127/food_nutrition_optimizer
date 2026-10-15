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

type RequestOptions = {
  query?: Record<string, QueryValue>
  body?: unknown
  /** CSRF token for state-changing requests by a signed-in user (see lib/auth.tsx). */
  csrf?: string | null
  signal?: AbortSignal
  /** Show the server's own message for 4xx answers (and 502-504 provider failures). Only for endpoints whose messages
   * are written for people (e.g. "Email or password is incorrect."); everything else gets the generic messages below. */
  serverMessages?: boolean
}

/** User-safe message for a failed request (see RequestOptions.serverMessages). */
async function errorMessage(response: Response, serverMessages: boolean): Promise<string> {
  if (serverMessages && ((response.status >= 400 && response.status < 500) || [502, 503, 504].includes(response.status))) {
    try {
      const detail = ((await response.json()) as { detail?: unknown }).detail
      if (typeof detail === 'string') return detail
    } catch {
      // fall through to the generic message
    }
  }
  if (response.status === 404) return 'Not found.'
  if (response.status === 422) return 'Some search values are invalid. Please adjust them and try again.'
  if (response.status === 429) return 'Too many requests in a short time. Please wait a moment and try again.'
  if (response.status >= 500) return 'The service is temporarily unavailable. Please try again shortly.'
  return `The service responded with an error (HTTP ${response.status}).`
}

// Cookies: `credentials: 'same-origin'` sends the httpOnly session cookie to our own API only. The session token is
// never visible to JavaScript, and nothing about the session is stored in localStorage or sessionStorage.
async function apiRequest<T>(method: string, path: string, options: RequestOptions = {}): Promise<T> {
  const headers: Record<string, string> = { Accept: 'application/json' }
  if (options.body !== undefined) headers['Content-Type'] = 'application/json'
  if (options.csrf) headers['X-CSRF-Token'] = options.csrf
  let response: Response
  try {
    response = await fetch(buildUrl(path, options.query), {
      method,
      headers,
      credentials: 'same-origin',
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      signal: options.signal,
    })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') throw error
    throw new ApiError(0, "Can't reach the Food Intelligence service. Check your connection and try again.")
  }
  if (!response.ok) throw new ApiError(response.status, await errorMessage(response, options.serverMessages ?? false))
  if (response.status === 204 || response.status === 205) return undefined as T
  return response.json() as Promise<T>
}

function apiGet<T>(path: string, query?: Record<string, QueryValue>, signal?: AbortSignal): Promise<T> {
  return apiRequest<T>('GET', path, { query, signal })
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
  source: { name: string; url: string | null; attribution: string; license: string; license_url: string | null }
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

// --- External recipes: TheMealDB (existing recipes) and Gemini (AI-generated suggestions) -----------

export type ExternalRecipeSummary = {
  provider: 'themealdb'
  id: string
  title: string
  image_url: string | null
  category: string | null
  area: string | null
  matched_ingredients: string[]
  provider_url: string
}

export type MealDbSearchResponse = {
  query_ingredients: string[]
  name: string | null
  results: ExternalRecipeSummary[]
  full_matches: number
  attribution: string
}

export type ExternalRecipeDetail = {
  provider: 'themealdb'
  id: string
  title: string
  category: string | null
  area: string | null
  image_url: string | null
  tags: string[]
  ingredients: { position: number; text: string; name: string; measure: string | null; ingredient: string | null }[]
  instructions: string[]
  source_url: string | null
  youtube_url: string | null
  provider_url: string
  attribution: string
  nutrition: RecipeNutrition | null
}

export type AiRecipe = {
  id: string
  title: string
  cuisine: string | null
  servings: number | null
  prep_minutes: number | null
  cook_minutes: number | null
  ingredients: { position: number; text: string; ingredient: string | null }[]
  instructions: string[]
  nutrition: RecipeNutrition | null
}

export type AiRecipesResponse = {
  label: 'AI-generated'
  provider: 'gemini'
  model: string
  notice: string
  recipes: AiRecipe[]
}

/** Most ingredients the AI generator accepts (the backend enforces the same limit). */
export const MAX_AI_INGREDIENTS = 10

export function searchMealDb(ingredients: string[], signal?: AbortSignal): Promise<MealDbSearchResponse> {
  return apiRequest('GET', '/api/mealdb/search', { query: { ingredient: ingredients.slice(0, 5) }, signal, serverMessages: true })
}

export function getMealDbRecipe(id: string, signal?: AbortSignal): Promise<ExternalRecipeDetail> {
  return apiRequest('GET', `/api/mealdb/recipes/${encodeURIComponent(id)}`, { signal, serverMessages: true })
}

/** Explicit user action only: every call uses the server's AI quota. */
export function generateAiRecipes(ingredients: string[], signal?: AbortSignal): Promise<AiRecipesResponse> {
  return apiRequest('POST', '/api/ai/recipes', {
    body: { ingredients: ingredients.slice(0, MAX_AI_INGREDIENTS), count: 3 },
    signal,
    serverMessages: true,
  })
}

// --- Accounts ----------------------------------------------------------------------------------

export type Me = { email: string; csrf_token: string }

export function getMe(signal?: AbortSignal): Promise<Me> {
  return apiGet('/api/auth/me', undefined, signal)
}

export function register(email: string, password: string): Promise<{ detail: string }> {
  return apiRequest('POST', '/api/auth/register', { body: { email, password }, serverMessages: true })
}

export function login(email: string, password: string): Promise<Me> {
  return apiRequest('POST', '/api/auth/login', { body: { email, password }, serverMessages: true })
}

export function logout(csrf: string): Promise<void> {
  return apiRequest('POST', '/api/auth/logout', { csrf })
}

export function deleteAccount(password: string, csrf: string): Promise<void> {
  return apiRequest('POST', '/api/auth/delete-account', { body: { password }, csrf, serverMessages: true })
}

// --- Favorites ---------------------------------------------------------------------------------

export type SavedRecipe = {
  slug: string
  title: string
  cuisine: string | null
  course: string | null
  total_minutes: number | null
  servings: number | null
  saved_at: string
}

export function getFavorites(signal?: AbortSignal): Promise<SavedRecipe[]> {
  return apiGet('/api/me/favorites', undefined, signal)
}

export function addFavorite(slug: string, csrf: string): Promise<void> {
  return apiRequest('PUT', `/api/me/favorites/${encodeURIComponent(slug)}`, { csrf })
}

export function removeFavorite(slug: string, csrf: string): Promise<void> {
  return apiRequest('DELETE', `/api/me/favorites/${encodeURIComponent(slug)}`, { csrf })
}

// --- Meal plan ---------------------------------------------------------------------------------

export type MealSlotKey = 'breakfast' | 'lunch' | 'dinner' | 'snacks'

export type PlanEntry = {
  date: string
  slot: MealSlotKey
  note: string | null
  servings: number | null
  recipe: { slug: string; title: string; servings: number | null } | null
  /** A recipe was planned but can no longer be shown (e.g. its source is no longer published). */
  recipe_unavailable: boolean
}

export type PlanEntryUpdate = { note?: string | null; recipe_slug?: string | null; servings?: number | null }

export function getMealPlan(start: string, end: string, signal?: AbortSignal): Promise<PlanEntry[]> {
  return apiGet('/api/me/meal-plan', { start, end }, signal)
}

export function setMeal(date: string, slot: MealSlotKey, update: PlanEntryUpdate, csrf: string): Promise<PlanEntry> {
  return apiRequest('PUT', `/api/me/meal-plan/${date}/${slot}`, { body: update, csrf, serverMessages: true })
}

export function clearMeal(date: string, slot: MealSlotKey, csrf: string): Promise<void> {
  return apiRequest('DELETE', `/api/me/meal-plan/${date}/${slot}`, { csrf })
}

export function clearMealRange(start: string, end: string, csrf: string): Promise<void> {
  return apiRequest('DELETE', '/api/me/meal-plan', { query: { start, end }, csrf })
}
