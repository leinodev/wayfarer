import type { QueryClient } from '@tanstack/react-query'

type RouterLike = {
  state: { location: { pathname: string } }
  navigate: (to: string, opts: { replace: boolean }) => Promise<void>
}

/**
 * A 401 means the session is over: forget cached data and go to the sign-in page. Once there,
 * late 401s (queries of the page just left) are ignored: clearing the cache again would strand
 * the sign-in page's own session check in "loading".
 */
export function unauthorizedHandler(queryClient: QueryClient, router: RouterLike) {
  return () => {
    if (router.state.location.pathname === '/login') return
    queryClient.clear()
    void router.navigate('/login', { replace: true })
  }
}
