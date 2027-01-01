import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, mockSignedOut, server, testUser } from '@/test/server'
import { Landing, renderRoutes } from '@/test/utils'

import { RedirectIfAuthed, RequireAuth } from './RequireAuth'

const routes = [
  {
    element: <RequireAuth />,
    children: [
      { path: '/today', element: <Landing name="today" /> },
      { path: '/welcome', element: <Landing name="welcome" /> },
    ],
  },
  {
    element: <RedirectIfAuthed />,
    children: [{ path: '/login', element: <Landing name="login" /> }],
  },
]

describe('RequireAuth', () => {
  it('redirects to /login without a session', async () => {
    mockSignedOut()
    renderRoutes(routes, '/today')
    expect(await screen.findByText('landed on login')).toBeInTheDocument()
  })

  it('sends a new account to the welcome flow first', async () => {
    mockSignedIn({ ...testUser, onboarded: false })
    renderRoutes(routes, '/today')
    expect(await screen.findByText('landed on welcome')).toBeInTheDocument()
  })

  it('renders the protected page with a session', async () => {
    mockSignedIn()
    renderRoutes(routes, '/today')
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
  })

  it('says the device is offline rather than blaming the server', async () => {
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    server.use(http.get(api('/users/me'), () => HttpResponse.error()))
    renderRoutes(routes, '/today')
    expect(await screen.findByRole('heading', { name: "You're offline" })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Try again' })).toBeInTheDocument()
    vi.restoreAllMocks()
  })

  it('shows a loading state while checking the session', () => {
    mockSignedIn()
    renderRoutes(routes, '/today')
    expect(screen.getByRole('status')).toHaveTextContent(/loading/i)
  })
})

describe('RedirectIfAuthed', () => {
  it('sends signed-in users from /login to /today', async () => {
    mockSignedIn()
    renderRoutes(routes, '/login')
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
  })
})
