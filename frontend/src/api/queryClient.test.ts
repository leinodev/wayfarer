import { QueryObserver } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'

import { ApiError } from './client'
import { createQueryClient, shouldRetry } from './queryClient'

async function runFailingQuery(error: unknown) {
  const onUnauthorized = vi.fn()
  const client = createQueryClient({ onUnauthorized })
  await client
    .fetchQuery({ queryKey: ['x'], queryFn: () => Promise.reject(error), retry: false })
    .catch(() => {})
  return onUnauthorized
}

describe('createQueryClient', () => {
  it('calls onUnauthorized when a query fails with 401', async () => {
    const cb = await runFailingQuery(new ApiError(401, 'unauthorized', 'Not authenticated'))
    expect(cb).toHaveBeenCalledTimes(1)
  })

  it('ignores other errors', async () => {
    const cb = await runFailingQuery(new ApiError(404, 'not_found', 'nope'))
    expect(cb).not.toHaveBeenCalled()
  })

  it('calls onUnauthorized when a mutation fails with 401', async () => {
    const onUnauthorized = vi.fn()
    const client = createQueryClient({ onUnauthorized })
    const mutation = client.getMutationCache().build(client, {
      mutationFn: () => Promise.reject(new ApiError(401, 'unauthorized', 'x')),
    })
    await mutation.execute(undefined).catch(() => {})
    expect(onUnauthorized).toHaveBeenCalledTimes(1)
  })

  it('does not redirect for the session probe itself', async () => {
    const onUnauthorized = vi.fn()
    const client = createQueryClient({ onUnauthorized })
    const observer = new QueryObserver(client, {
      queryKey: ['me'],
      queryFn: () => Promise.reject(new ApiError(401, 'unauthorized', 'x')),
      retry: false,
      meta: { skipAuthRedirect: true },
    })
    await observer.refetch().catch(() => {})
    expect(onUnauthorized).not.toHaveBeenCalled()
  })
})

describe('shouldRetry', () => {
  it.each([
    [new ApiError(400, 'bad_request', 'x'), 0, false],
    [new ApiError(404, 'not_found', 'x'), 0, false],
    [new ApiError(500, 'internal_error', 'x'), 0, true],
    [new ApiError(503, 'http_error', 'x'), 2, false],
    [new TypeError('network down'), 1, true],
  ])('%s after %i failures → %s', (error, failures, expected) => {
    expect(shouldRetry(failures, error)).toBe(expected)
  })
})
