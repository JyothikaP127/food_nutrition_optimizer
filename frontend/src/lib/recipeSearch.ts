// Recipe search criteria and their URL representation.
// Keeping the search in the URL makes results shareable and lets the Home page
// hand ingredients to the Find Recipes page with a normal link.

export const CUISINES = [
  'Indian',
  'Italian',
  'Mexican',
  'Chinese',
  'Japanese',
  'Thai',
  'Mediterranean',
  'Middle Eastern',
  'American',
] as const

export const DIETS = [
  'Vegetarian',
  'Vegan',
  'Gluten-free',
  'Dairy-free',
  'High-protein',
  'Low-carb',
] as const

export const MAX_TIME_OPTIONS = [
  { value: '', label: 'Any time' },
  { value: '15', label: '15 min or less' },
  { value: '30', label: '30 min or less' },
  { value: '45', label: '45 min or less' },
  { value: '60', label: '1 hour or less' },
] as const

export const MAX_INGREDIENTS = 20

/** The only recipe id that renders until real recipes exist: a clearly labelled page layout. */
export const LAYOUT_EXAMPLE_ID = 'example'

export type RecipeSearch = {
  ingredients: string[]
  cuisine: string // '' means any cuisine
  diets: string[]
  maxTime: string // '' means any time
}

export const EMPTY_SEARCH: RecipeSearch = { ingredients: [], cuisine: '', diets: [], maxTime: '' }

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
    cuisine: (CUISINES as readonly string[]).includes(cuisine) ? cuisine : '',
    diets: params.getAll('diet').filter((d) => (DIETS as readonly string[]).includes(d)),
    maxTime: MAX_TIME_OPTIONS.some((o) => o.value === maxTime) ? maxTime : '',
  }
}

export function toSearchParams(search: RecipeSearch): URLSearchParams {
  const params = new URLSearchParams()
  search.ingredients.forEach((i) => params.append('ingredient', i))
  if (search.cuisine) params.set('cuisine', search.cuisine)
  search.diets.forEach((d) => params.append('diet', d))
  if (search.maxTime) params.set('maxTime', search.maxTime)
  return params
}

export function activeFilterCount(search: RecipeSearch): number {
  return (search.cuisine ? 1 : 0) + search.diets.length + (search.maxTime ? 1 : 0)
}
