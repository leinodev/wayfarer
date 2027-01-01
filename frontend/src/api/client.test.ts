import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api as path, server } from '@/test/server'

import { api, ApiError, fieldErrors } from './client'

describe('api()', () => {
  it('returns parsed JSON on success', async () => {
    server.use(http.get(path('/things'), () => HttpResponse.json([{ id: 1 }])))
    await expect(api('/things')).resolves.toEqual([{ id: 1 }])
  })

  it('returns undefined for 204 No Content', async () => {
    server.use(http.delete(path('/things/1'), () => new HttpResponse(null, { status: 204 })))
    await expect(api('/things/1', { method: 'DELETE' })).resolves.toBeUndefined()
  })

  it('sends JSON bodies', async () => {
    let seen: { body: unknown; type: string | null } | undefined
    server.use(
      http.post(path('/things'), async ({ request }) => {
        seen = { body: await request.json(), type: request.headers.get('content-type') }
        return HttpResponse.json({ ok: true }, { status: 201 })
      }),
    )
    await api('/things', { method: 'POST', json: { name: 'Health' } })
    expect(seen).toEqual({ body: { name: 'Health' }, type: 'application/json' })
  })

  it('includes the session cookie on every request', async () => {
    // Node's fetch drops `credentials` when MSW rebuilds the Request, so assert on the call itself.
    const spy = vi.spyOn(globalThis, 'fetch')
    server.use(http.get(path('/things'), () => HttpResponse.json([])))
    await api('/things')
    expect(spy.mock.calls[0][1]).toMatchObject({ credentials: 'include' })
    spy.mockRestore()
  })

  it('throws ApiError built from the error envelope', async () => {
    server.use(
      http.get(path('/goals/x'), () =>
        HttpResponse.json(
          { error: { code: 'not_found', message: 'Goal not found', details: { id: 'x' } } },
          { status: 404 },
        ),
      ),
    )
    const err = await api('/goals/x').catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect(err).toMatchObject({
      status: 404,
      code: 'not_found',
      message: 'Goal not found',
      details: { id: 'x' },
    })
  })

  it('falls back gracefully when the error body is not JSON', async () => {
    server.use(
      http.get(path('/boom'), () => new HttpResponse('upstream exploded', { status: 502 })),
    )
    const err = await api('/boom').catch((e: unknown) => e)
    expect(err).toMatchObject({ status: 502, code: 'unknown' })
  })
})

describe('fieldErrors()', () => {
  it('maps validation details to field messages', () => {
    const err = new ApiError(422, 'validation_error', 'Invalid request', [
      { loc: ['body', 'email'], msg: 'value is not a valid email address', type: 'value_error' },
      { loc: ['body', 'password'], msg: 'String should have at least 10 characters', type: 'x' },
    ])
    expect(fieldErrors(err)).toEqual({
      email: 'value is not a valid email address',
      password: 'String should have at least 10 characters',
    })
  })

  it('maps a single-field application error', () => {
    const err = new ApiError(422, 'validation_error', 'Current password is incorrect', {
      field: 'current_password',
    })
    expect(fieldErrors(err)).toEqual({ current_password: 'Current password is incorrect' })
  })

  it('returns nothing for non-validation errors', () => {
    expect(fieldErrors(new ApiError(500, 'internal_error', 'x'))).toEqual({})
    expect(fieldErrors(new Error('network'))).toEqual({})
  })
})
