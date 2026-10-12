import type { IconName } from '../ui/Icon'

export type NavItem = { to: string; label: string; icon: IconName; end?: boolean }

// Single source of truth for the main navigation (header and footer).
export const NAV_ITEMS: NavItem[] = [
  { to: '/', label: 'Home', icon: 'home', end: true },
  { to: '/recipes', label: 'Find Recipes', icon: 'search' },
  { to: '/nutrition', label: 'Nutrition', icon: 'chart' },
  { to: '/meal-planner', label: 'Meal Planner', icon: 'calendar' },
  { to: '/favorites', label: 'Favorites', icon: 'heart' },
]
