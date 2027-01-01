import { QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ReactElement } from 'react'
import { createMemoryRouter, type RouteObject } from 'react-router'
import { RouterProvider } from 'react-router/dom'

import { createQueryClient } from '@/api/queryClient'

/**
 * Render routes inside a fresh QueryClient and memory router.
 * Extra routes (e.g. redirect targets) can be passed so navigation is observable.
 */
export function renderRoutes(routes: RouteObject[], initialPath = '/') {
  const queryClient = createQueryClient({ onUnauthorized: () => {} })
  queryClient.setDefaultOptions({
    queries: { retry: false, staleTime: 0 },
    mutations: { retry: false },
  })
  const router = createMemoryRouter(routes, { initialEntries: [initialPath] })
  const user = userEvent.setup()
  const view = render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>,
  )
  return { ...view, user, router, queryClient }
}

export function renderPage(
  element: ReactElement,
  path = '/',
  extraRoutes: RouteObject[] = [],
  initialEntry = path,
) {
  return renderRoutes([{ path, element }, ...extraRoutes], initialEntry)
}

/** A route element that just shows where the app navigated to. */
export function Landing({ name }: { name: string }) {
  return <p>landed on {name}</p>
}
