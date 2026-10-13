// Recipe search criteria and their URL representation. Cuisine and diet values are not hard-coded:
// the available options come from the API (/api/recipes/filters), which reports only what exists in the data.
// Keeping the search in the URL makes results shareable and lets the Home page
// hand ingredients to the Find Recipes page with a normal link.

export const MAX_TIME_OPTIONS = [
  { value: '', label: 'Any time' },
  { value: '15', label: '15 min or less' },
  { value: '30', label: '30 min or less' },
  { value: '45', label: '45 min or less' },
  { value: '60', label: '1 hour or less' },
] as const

export const MAX_INGREDIENTS = 20
const MAX_FILTER_LENGTH = 80

export type RecipeSearch = {
  ingredients: string[]
  cuisine: string // '' means any cuisine
  diets: string[] // diet tag codes, e.g. "vegetarian"
  maxTime: string // '' means any time
  page: number // 1-based results page, kept in the URL so back/forward move between pages
}

export const EMPTY_SEARCH: RecipeSearch = { ingredients: [], cuisine: '', diets: [], maxTime: '', page: 1 }
const MAX_PAGE = 500

/** Trim, lower-case and collapse whitespace so "  Red  Onion " and "red onion" match. */
export function normalizeIngredient(raw: string): string {
  return raw.trim().replace(/\s+/g, ' ').toLowerCase()
}

/** Split free text such as "eggs, spinach, rice" into normalised, de-duplicated names. */
export function parseIngredientText(text: string): string[] {
  return text.split(',').map(normalizeIngredient).filter(Boolean)
}

export function addIngredients(current: string[], additions: string[]): string[] {
  const next = [...current]
  for (const name of additions) {
    if (next.length >= MAX_INGREDIENTS) break
    if (!next.includes(name)) next.push(name)
  }
  return next
}

export function parseRecipeSearch(params: URLSearchParams): RecipeSearch {
  const cuisine = params.get('cuisine') ?? ''
  const maxTime = params.get('maxTime') ?? ''
  return {
    ingredients: addIngredients([], params.getAll('ingredient').map(normalizeIngredient).filter(Boolean)),
    cuisine: cuisine.length <= MAX_FILTER_LENGTH ? cuisine : '',
    diets: params.getAll('diet').filter((d) => d && d.length <= MAX_FILTER_LENGTH),
    maxTime: MAX_TIME_OPTIONS.some((o) => o.value === maxTime) ? maxTime : '',
    page: parsePage(params.get('page')),
  }
}

function parsePage(raw: string | null): number {
  const n = raw && /^\d+$/.test(raw) ? Number(raw) : 1
  return n >= 1 && n <= MAX_PAGE ? n : 1
}

export function toSearchParams(search: RecipeSearch): URLSearchParams {
  const params = new URLSearchParams()
  search.ingredients.forEach((i) => params.append('ingredient', i))
  if (search.cuisine) params.set('cuisine', search.cuisine)
  search.diets.forEach((d) => params.append('diet', d))
  if (search.maxTime) params.set('maxTime', search.maxTime)
  if (search.page > 1) params.set('page', String(search.page))
  return params
}

export function activeFilterCount(search: RecipeSearch): number {
  return (search.cuisine ? 1 : 0) + search.diets.length + (search.maxTime ? 1 : 0)
}
