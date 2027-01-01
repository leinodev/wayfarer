import { QueryClient } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'

import { unauthorizedHandler } from './unauthorized'

function fakeRouter(pathname: string) {
  return { state: { location: { pathname } }, navigate: vi.fn(() => Promise.resolve()) }
}

describe('unauthorizedHandler', () => {
  it('forgets cached data and goes to the sign-in page', () => {
    const qc = new QueryClient()
    qc.setQueryData(['goals'], [1])
    const router = fakeRouter('/today')
    unauthorizedHandler(qc, router)()
    expect(qc.getQueryData(['goals'])).toBeUndefined()
    expect(router.navigate).toHaveBeenCalledWith('/login', { replace: true })
  })

  it('does nothing once on the sign-in page', () => {
    // A late 401 from the page just left (e.g. after signing out) must not clear the cache
    // under the sign-in page: its session check would be stranded, loading forever.
    const qc = new QueryClient()
    qc.setQueryData(['me'], null)
    const router = fakeRouter('/login')
    unauthorizedHandler(qc, router)()
    expect(qc.getQueryCache().find({ queryKey: ['me'] })).toBeDefined()
    expect(router.navigate).not.toHaveBeenCalled()
  })
})
