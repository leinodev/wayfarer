import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, apiError, mockSignedOut, server, testUser } from '@/test/server'
import { Landing, renderPage } from '@/test/utils'

import { CompleteSignupPage } from './CompleteSignupPage'
import { ConfirmEmailPage } from './ConfirmEmailPage'
import { ForgotPasswordPage } from './ForgotPasswordPage'
import { LinkAccountPage } from './LinkAccountPage'
import { ResetPasswordPage } from './ResetPasswordPage'
import { VerifyEmailPage } from './VerifyEmailPage'

const today = [{ path: '/today', element: <Landing name="today" /> }]
const expired = () =>
  apiError(400, 'link_expired', 'This link has expired or has already been used. Ask for a new one.')

function captureBody(path: string, response: () => Response) {
  const seen: { body?: unknown } = {}
  server.use(
    http.post(api(path), async ({ request }) => {
      seen.body = await request.json()
      return response()
    }),
  )
  return seen
}

describe('CompleteSignupPage', () => {
  it('reads the token from the link, sets the password and lands on Today', async () => {
    mockSignedOut()
    const seen = captureBody('/auth/register/complete', () => HttpResponse.json(testUser, { status: 201 }))
    const { user, router } = renderPage(<CompleteSignupPage />, '/signup', today)
    await router.navigate('/signup#token=tok-1', { replace: true })
    await user.type(await screen.findByLabelText('Password'), 'a-very-good-password')
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
    expect(seen.body).toEqual({ token: 'tok-1', password: 'a-very-good-password' })
  })

  it('removes the token from the address bar', async () => {
    mockSignedOut()
    const { router } = renderPage(<CompleteSignupPage />, '/signup', today)
    await router.navigate('/signup#token=tok-1', { replace: true })
    await waitFor(() => expect(router.state.location.hash).toBe(''))
  })

  it('explains an expired link and offers to start again', async () => {
    mockSignedOut()
    server.use(http.post(api('/auth/register/complete'), expired))
    const { user, router } = renderPage(<CompleteSignupPage />, '/signup', today)
    await router.navigate('/signup#token=old', { replace: true })
    await user.type(await screen.findByLabelText('Password'), 'a-very-good-password')
    await user.click(screen.getByRole('button', { name: 'Create account' }))
    expect(await screen.findByText(/has expired/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Start again' })).toHaveAttribute('href', '/register')
  })

  it('says so when the link has no token', async () => {
    mockSignedOut()
    renderPage(<CompleteSignupPage />, '/signup', today)
    expect(await screen.findByText(/this link is incomplete/i)).toBeInTheDocument()
  })
})

describe('ForgotPasswordPage', () => {
  it('always says the same thing after sending', async () => {
    mockSignedOut()
    const seen = captureBody('/auth/password/forgot', () => HttpResponse.json({ status: 'sent' }, { status: 202 }))
    const { user } = renderPage(<ForgotPasswordPage />, '/forgot-password')
    await user.type(screen.getByLabelText('Email'), 'ana@example.com')
    await user.click(screen.getByRole('button', { name: 'Send reset link' }))
    expect(await screen.findByRole('heading', { name: 'Check your inbox' })).toBeInTheDocument()
    expect(screen.getByText(/if an account exists for ana@example.com/i)).toBeInTheDocument()
    expect(seen.body).toEqual({ email: 'ana@example.com' })
  })
})

describe('ResetPasswordPage', () => {
  it('sets the new password and lands on Today', async () => {
    mockSignedOut()
    const seen = captureBody('/auth/password/reset', () => HttpResponse.json(testUser))
    const { user, router } = renderPage(<ResetPasswordPage />, '/reset-password', today)
    await router.navigate('/reset-password#token=r-1', { replace: true })
    await user.type(await screen.findByLabelText('New password'), 'brand-new-password-1')
    await user.click(screen.getByRole('button', { name: 'Set password' }))
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
    expect(seen.body).toEqual({ token: 'r-1', password: 'brand-new-password-1' })
  })

  it('requires 10 or more characters', async () => {
    mockSignedOut()
    const { user, router } = renderPage(<ResetPasswordPage />, '/reset-password', today)
    await router.navigate('/reset-password#token=r-1', { replace: true })
    await user.type(await screen.findByLabelText('New password'), 'short')
    await user.click(screen.getByRole('button', { name: 'Set password' }))
    expect(await screen.findByText(/at least 10 characters/i)).toBeInTheDocument()
  })

  it('offers a new link when this one has expired', async () => {
    mockSignedOut()
    server.use(http.post(api('/auth/password/reset'), expired))
    const { user, router } = renderPage(<ResetPasswordPage />, '/reset-password', today)
    await router.navigate('/reset-password#token=old', { replace: true })
    await user.type(await screen.findByLabelText('New password'), 'brand-new-password-1')
    await user.click(screen.getByRole('button', { name: 'Set password' }))
    expect(await screen.findByRole('link', { name: 'Send a new link' })).toHaveAttribute('href', '/forgot-password')
  })
})

describe('VerifyEmailPage', () => {
  it('confirms the address as soon as it opens, once', async () => {
    mockSignedOut()
    let calls = 0
    server.use(
      http.post(api('/auth/verify'), () => {
        calls += 1
        return HttpResponse.json({ status: 'verified' })
      }),
    )
    const { router } = renderPage(<VerifyEmailPage />, '/verify-email', today)
    await router.navigate('/verify-email#token=v-1', { replace: true })
    expect(await screen.findByRole('heading', { name: 'Email confirmed' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Continue' })).toHaveAttribute('href', '/today')
    expect(calls).toBe(1)
  })

  it('explains an expired link', async () => {
    mockSignedOut()
    server.use(http.post(api('/auth/verify'), expired))
    const { router } = renderPage(<VerifyEmailPage />, '/verify-email', today)
    await router.navigate('/verify-email#token=old', { replace: true })
    expect(await screen.findByText(/has expired/i)).toBeInTheDocument()
  })
})

describe('ConfirmEmailPage', () => {
  it('switches the address and shows the new one', async () => {
    mockSignedOut()
    server.use(
      http.post(api('/auth/email/confirm'), () =>
        HttpResponse.json({ ...testUser, email: 'new@example.com' }),
      ),
    )
    const { router } = renderPage(<ConfirmEmailPage />, '/confirm-email', today)
    await router.navigate('/confirm-email#token=c-1', { replace: true })
    expect(await screen.findByText(/your email is now new@example.com/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Continue' })).toHaveAttribute('href', '/today')
  })
})

describe('LinkAccountPage', () => {
  it('asks for the existing account password, then connects and signs in', async () => {
    mockSignedOut()
    server.use(
      http.post(api('/auth/oauth/link/info'), () =>
        HttpResponse.json({ provider: 'google', email: 'ada@example.com', has_password: true }),
      ),
    )
    const seen = captureBody('/auth/oauth/link', () => HttpResponse.json(testUser))
    const { user, router } = renderPage(<LinkAccountPage />, '/link-account', today)
    await router.navigate('/link-account#token=l-1', { replace: true })
    expect(await screen.findByRole('heading', { name: 'Connect Google' })).toBeInTheDocument()
    expect(screen.getByText(/ada@example.com already has a Wayfarer account/i)).toBeInTheDocument()
    await user.type(screen.getByLabelText('Password'), 'correct-horse-battery')
    await user.click(screen.getByRole('button', { name: 'Connect and sign in' }))
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
    expect(seen.body).toEqual({ token: 'l-1', password: 'correct-horse-battery' })
  })

  it('shows a wrong password', async () => {
    mockSignedOut()
    server.use(
      http.post(api('/auth/oauth/link/info'), () =>
        HttpResponse.json({ provider: 'apple', email: 'ada@example.com', has_password: true }),
      ),
      http.post(api('/auth/oauth/link'), () => apiError(401, 'unauthorized', 'Incorrect password')),
    )
    const { user, router } = renderPage(<LinkAccountPage />, '/link-account', today)
    await router.navigate('/link-account#token=l-1', { replace: true })
    await user.type(await screen.findByLabelText('Password'), 'nope-nope-nope')
    await user.click(screen.getByRole('button', { name: 'Connect and sign in' }))
    expect(await screen.findByText('Incorrect password')).toBeInTheDocument()
  })

  it('explains what to do when the account has no password', async () => {
    mockSignedOut()
    server.use(
      http.post(api('/auth/oauth/link/info'), () =>
        HttpResponse.json({ provider: 'google', email: 'ada@example.com', has_password: false }),
      ),
    )
    const { router } = renderPage(<LinkAccountPage />, '/link-account', today)
    await router.navigate('/link-account#token=l-1', { replace: true })
    expect(await screen.findByText(/sign in the way you usually do/i)).toBeInTheDocument()
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login')
  })
})
