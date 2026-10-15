import { lazy } from 'react'

// Pages are code-split: each one downloads the first time it's visited.
export const HomePage = lazy(() => import('./HomePage'))
export const FindRecipesPage = lazy(() => import('./FindRecipesPage'))
export const RecipeDetailsPage = lazy(() => import('./RecipeDetailsPage'))
export const NutritionExplorerPage = lazy(() => import('./NutritionExplorerPage'))
export const MealPlannerPage = lazy(() => import('./MealPlannerPage'))
export const FavoritesPage = lazy(() => import('./FavoritesPage'))
export const NotFoundPage = lazy(() => import('./NotFoundPage'))
export const SignInPage = lazy(() => import('./SignInPage'))
export const RegisterPage = lazy(() => import('./RegisterPage'))
export const AccountPage = lazy(() => import('./AccountPage'))
export const DataSourcesPage = lazy(() => import('./DataSourcesPage'))
export const ExternalRecipePage = lazy(() => import('./ExternalRecipePage'))
