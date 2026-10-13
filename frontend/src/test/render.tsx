import { render } from '@testing-library/react'
import type { ReactElement } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'

/** Render one or more routes in an in-memory router; returns the router so tests can navigate. */
export function renderRoutes(routes: { path: string; element: ReactElement }[], initialPath: string) {
  const router = createMemoryRouter(routes, { initialEntries: [initialPath] })
  const utils = render(<RouterProvider router={router} />)
  return { router, ...utils }
}
