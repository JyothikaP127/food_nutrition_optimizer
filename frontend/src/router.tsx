import { createBrowserRouter } from 'react-router'
import { AppLayout } from './components/layout/AppLayout'
import {
  AccountPage,
  FavoritesPage,
  FindRecipesPage,
  HomePage,
  MealPlannerPage,
  NotFoundPage,
  NutritionExplorerPage,
  RecipeDetailsPage,
  RegisterPage,
  SignInPage,
} from './pages/lazyPages'
import RouteErrorPage from './pages/RouteErrorPage'

export const router = createBrowserRouter([
  {
    element: <AppLayout />,
    children: [
      {
        // Errors in any page render inside the layout, so navigation stays usable.
        errorElement: <RouteErrorPage />,
        children: [
          { index: true, element: <HomePage /> },
          { path: 'recipes', element: <FindRecipesPage /> },
          { path: 'recipes/:recipeId', element: <RecipeDetailsPage /> },
          { path: 'nutrition', element: <NutritionExplorerPage /> },
          { path: 'meal-planner', element: <MealPlannerPage /> },
          { path: 'favorites', element: <FavoritesPage /> },
          { path: 'sign-in', element: <SignInPage /> },
          { path: 'register', element: <RegisterPage /> },
          { path: 'account', element: <AccountPage /> },
          { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
])
