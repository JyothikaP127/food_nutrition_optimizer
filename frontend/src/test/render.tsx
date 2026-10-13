import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { createMemoryRouter, Outlet, RouterProvider } from 'react-router'
import { AuthProvider } from '../lib/auth'

/** Render one or more routes in an in-memory router; returns the router so tests can navigate.
 * Routes sit inside <AuthProvider>, as in the app: it asks GET /api/auth/me once (mock it to sign a user in;
 * any non-200 answer, including the mock's default 404, means "signed out"). */
export function renderRoutes(routes: { path: string; element: ReactElement }[], initialPath: string) {
  const router = createMemoryRouter(
    [{ element: <AuthProvider><Outlet /></AuthProvider>, children: routes }],
    { initialEntries: [initialPath] },
  )
  const utils = render(<RouterProvider router={router} />)
  return { router, ...utils }
}
