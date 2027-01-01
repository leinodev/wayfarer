import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { track } from '@/lib/analytics'

import { api, mockMeta, mockProviders, mockSignedOut, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { RegisterPage } from './RegisterPage'

vi.mock('@/lib/analytics', () => ({ track: vi.fn() }))

function setup() {
  mockSignedOut()
  return renderPage(<RegisterPage />, '/register')
}

async function fillForm(user: ReturnType<typeof setup>['user']) {
  await user.type(screen.getByLabelText(/name/i), 'Ada')
  await user.type(screen.getByLabelText(/email/i), 'ada@example.com')
}

describe('RegisterPage', () => {
  it('pre-fills the browser timezone', () => {
    setup()
    expect(screen.getByLabelText(/timezone/i)).toHaveValue(
      Intl.DateTimeFormat().resolvedOptions().timeZone,
    )
  })

  it('asks for no password: that comes after the emailed link', () => {
    setup()
    expect(screen.queryByLabelText(/password/i)).not.toBeInTheDocument()
  })

  it('sends the link and says to check the inbox', async () => {
    let body: Record<string, unknown> | undefined
    server.use(
      http.post(api('/auth/register'), async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({ status: 'sent' }, { status: 202 })
      }),
    )
    const { user } = setup()
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: /create account/i }))
    expect(await screen.findByRole('heading', { name: 'Check your inbox' })).toBeInTheDocument()
    expect(screen.getByText(/ada@example.com/)).toBeInTheDocument()
    expect(body).toEqual({
      display_name: 'Ada',
      email: 'ada@example.com',
      timezone: expect.any(String),
    })
  })

  it('counts the sign-up request (no personal data)', async () => {
    server.use(http.post(api('/auth/register'), () => HttpResponse.json({ status: 'sent' }, { status: 202 })))
    const { user } = setup()
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: /create account/i }))
    await screen.findByRole('heading', { name: 'Check your inbox' })
    expect(track).toHaveBeenCalledWith('signup-requested')
  })

  it('asks for an invite code during the closed beta', async () => {
    let body: Record<string, unknown> | undefined
    mockMeta({ invite_only: true })
    server.use(
      http.post(api('/auth/register'), async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({ status: 'sent' }, { status: 202 })
      }),
    )
    const { user } = setup()
    const code = await screen.findByLabelText('Invite code')
    expect(screen.getByText(/closed beta/i)).toBeInTheDocument()
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: /create account/i }))
    expect(await screen.findByText('Enter your invite code')).toBeInTheDocument()
    await user.type(code, 'wayf-abcd-efgh')
    await user.click(screen.getByRole('button', { name: /create account/i }))
    await screen.findByRole('heading', { name: 'Check your inbox' })
    expect(body).toMatchObject({ invite_code: 'wayf-abcd-efgh' })
  })

  it('shows a refused invite code on its field', async () => {
    mockMeta({ invite_only: true })
    server.use(
      http.post(api('/auth/register'), () =>
        HttpResponse.json(
          {
            error: {
              code: 'validation_error',
              message: 'Invalid sign-up',
              details: [{ loc: ['body', 'invite_code'], msg: "That invite code isn't valid", type: 'value_error' }],
            },
          },
          { status: 422 },
        ),
      ),
    )
    const { user } = setup()
    await user.type(await screen.findByLabelText('Invite code'), 'WAYF-AAAA-AAAA')
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: /create account/i }))
    expect(await screen.findByText("That invite code isn't valid")).toBeInTheDocument()
  })

  it('has no invite field when sign-up is open', async () => {
    setup()
    await screen.findByRole('button', { name: /create account/i })
    expect(screen.queryByLabelText('Invite code')).not.toBeInTheDocument()
  })

  it('validates before calling the API', async () => {
    const { user } = setup()
    await user.click(screen.getByRole('button', { name: /create account/i }))
    expect(await screen.findByText(/tell us what to call you/i)).toBeInTheDocument()
    expect(screen.getByText(/enter a valid email/i)).toBeInTheDocument()
  })

  it('shows a rate limit as a form error', async () => {
    server.use(
      http.post(api('/auth/register'), () =>
        HttpResponse.json(
          { error: { code: 'rate_limited', message: 'Too many requests. Try again in about 5 min.', details: null } },
          { status: 429 },
        ),
      ),
    )
    const { user } = setup()
    await fillForm(user)
    await user.click(screen.getByRole('button', { name: /create account/i }))
    expect(await screen.findByText(/too many requests/i)).toBeInTheDocument()
  })

  it('offers Google and Apple when the server enables them', async () => {
    mockProviders(['google', 'apple'])
    setup()
    expect(await screen.findByRole('link', { name: 'Continue with Google' })).toHaveAttribute(
      'href',
      '/api/auth/oauth/google/start',
    )
    expect(screen.getByRole('link', { name: 'Continue with Apple' })).toHaveAttribute(
      'href',
      '/api/auth/oauth/apple/start',
    )
  })
})
