import type { Breadcrumb, ErrorEvent } from '@sentry/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'

const sentryInit = vi.fn()
vi.mock('@sentry/react', () => ({ init: (options: unknown) => sentryInit(options) }))

const { DATA_COLLECTION, beforeBreadcrumb, beforeSend, initMonitoring } = await import('./monitoring')

const SECRET = 'my secret goal title'
const EMAIL = 'someone@example.com'

function realisticEvent(): ErrorEvent {
  return {
    type: undefined,
    request: {
      url: `https://app.example.test/goals/1?q=${SECRET}`,
      method: 'GET',
      query_string: `q=${SECRET}`,
      data: { title: SECRET },
      cookies: { wayfarer_session: 'jwt' },
      headers: { 'User-Agent': 'Mozilla/5.0', Referer: `https://app.example.test/?q=${SECRET}` },
    },
    user: { id: 'u-1', email: EMAIL, ip_address: '203.0.113.7' },
    exception: {
      values: [
        {
          type: 'TypeError',
          value: `Cannot read ${SECRET}`,
          stacktrace: { frames: [{ filename: 'app.js', lineno: 3, vars: { title: SECRET } }] },
        },
      ],
    },
    extra: { title: SECRET },
    breadcrumbs: [{ category: 'ui.input', message: SECRET }],
  }
}

describe('beforeSend', () => {
  it('removes every piece of user text', () => {
    const text = JSON.stringify(beforeSend(realisticEvent()))
    expect(text).not.toContain(SECRET)
    expect(text).not.toContain(EMAIL)
    expect(text).not.toContain('203.0.113.7')
    expect(text).not.toContain('jwt')
  })

  it('keeps what is needed to debug', () => {
    const event = beforeSend(realisticEvent())
    expect(event.user).toEqual({ id: 'u-1' })
    expect(event.request).toEqual({
      url: 'https://app.example.test/goals/1',
      method: 'GET',
      headers: { 'User-Agent': 'Mozilla/5.0' },
    })
    const [exc] = event.exception?.values ?? []
    expect(exc.type).toBe('TypeError')
    expect(exc.stacktrace?.frames?.[0]).toEqual({ filename: 'app.js', lineno: 3 })
    expect(event.breadcrumbs).toEqual([])
  })

  it('leaves an event without a request alone', () => {
    expect(beforeSend({ type: undefined, message: 'x' })).toEqual({ type: undefined, message: 'x' })
  })
})

describe('beforeBreadcrumb', () => {
  it.each(['ui.input', 'ui.click', 'console'])('drops %s breadcrumbs', (category) => {
    expect(beforeBreadcrumb({ category, message: SECRET })).toBeNull()
  })

  it('keeps fetch breadcrumbs as method, path and status', () => {
    const crumb: Breadcrumb = {
      category: 'fetch',
      data: {
        method: 'POST',
        url: `/api/goals?q=${SECRET}`,
        status_code: 201,
        request_body_size: 30,
      },
    }
    expect(beforeBreadcrumb(crumb)).toEqual({
      category: 'fetch',
      data: { method: 'POST', url: '/api/goals', status_code: 201 },
    })
  })

  it('strips queries from navigation breadcrumbs', () => {
    const crumb: Breadcrumb = { category: 'navigation', data: { from: '/a?x=1', to: `/b?q=${SECRET}` } }
    expect(beforeBreadcrumb(crumb)).toEqual({ category: 'navigation', data: { from: '/a', to: '/b' } })
  })
})

describe('initMonitoring', () => {
  beforeEach(() => sentryInit.mockClear())

  it('is off without a DSN', () => {
    expect(initMonitoring('')).toBe(false)
    expect(sentryInit).not.toHaveBeenCalled()
  })

  it('starts the SDK with nothing personal collected', () => {
    expect(initMonitoring('https://key@glitchtip.example.test/1', 'abc123')).toBe(true)
    expect(sentryInit).toHaveBeenCalledWith(
      expect.objectContaining({
        dsn: 'https://key@glitchtip.example.test/1',
        release: 'abc123',
        dataCollection: DATA_COLLECTION,
        beforeSend,
        beforeBreadcrumb,
      }),
    )
    expect(DATA_COLLECTION).toMatchObject({
      userInfo: false,
      cookies: false,
      httpBodies: [],
      urlQueryParams: false,
      stackFrameVariables: false,
    })
  })
})
