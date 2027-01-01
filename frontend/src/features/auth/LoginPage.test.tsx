import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, apiError, mockProviders, mockSignedOut, server, testUser } from '@/test/server'
import { Landing, renderPage, renderRoutes } from '@/test/utils'

import { LoginPage } from './LoginPage'

const routes = [{ path: '/today', element: <Landing name="today" /> }]

function setup() {
  mockSignedOut()
  return renderPage(<LoginPage />, '/login', routes)
}

describe('LoginPage', () => {
  it('validates before calling the API', async () => {
    let called = false
    server.use(
      http.post(api('/auth/login'), () => {
        called = true
        return HttpResponse.json(testUser)
      }),
    )
    const { user } = setup()
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText(/enter a valid email/i)).toBeInTheDocument()
    expect(screen.getByText(/enter your password/i)).toBeInTheDocument()
    expect(called).toBe(false)
  })

  it('signs in and lands on Today', async () => {
    let body: unknown
    server.use(
      http.post(api('/auth/login'), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(testUser)
      }),
    )
    const { user } = setup()
    await user.type(screen.getByLabelText(/email/i), 'ada@example.com')
    await user.type(screen.getByLabelText(/password/i), 'a-very-good-password')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
    expect(body).toEqual({ email: 'ada@example.com', password: 'a-very-good-password' })
  })

  it('shows the server error for bad credentials', async () => {
    server.use(
      http.post(api('/auth/login'), () =>
        apiError(401, 'unauthorized', 'Invalid email or password'),
      ),
    )
    const { user } = setup()
    await user.type(screen.getByLabelText(/email/i), 'ada@example.com')
    await user.type(screen.getByLabelText(/password/i), 'wrong-password')
    await user.click(screen.getByRole('button', { name: /sign in/i }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Invalid email or password')
  })

  it('links to registration', () => {
    setup()
    expect(screen.getByRole('link', { name: /create an account/i })).toHaveAttribute(
      'href',
      '/register',
    )
  })

  it('links to password recovery', () => {
    setup()
    expect(screen.getByRole('link', { name: 'Forgot password?' })).toHaveAttribute('href', '/forgot-password')
  })

  it('offers Google sign-in when enabled', async () => {
    mockProviders(['google'])
    setup()
    expect(await screen.findByRole('link', { name: 'Continue with Google' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: 'Continue with Apple' })).not.toBeInTheDocument()
  })

  it('explains that new accounts need an invite during the closed beta', async () => {
    mockSignedOut()
    renderRoutes([{ path: '/login', element: <LoginPage /> }], '/login?error=invite_required')
    expect(await screen.findByText(/closed beta/i)).toHaveTextContent('invite code')
  })

  it('explains a Google or Apple sign-in that did not complete', async () => {
    mockSignedOut()
    renderRoutes([{ path: '/login', element: <LoginPage /> }], '/login?error=oauth')
    expect(await screen.findByText(/didn't complete/i)).toBeInTheDocument()
  })
})

