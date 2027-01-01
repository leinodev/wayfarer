import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, apiError, mockProviders, mockSignedIn, server, testUser } from '@/test/server'
import { Landing, renderRoutes } from '@/test/utils'

import { SettingsPage } from './SettingsPage'

function setup(path = '/settings', user = testUser) {
  mockSignedIn(user)
  server.use(
    http.get(api('/users/me/identities'), () => HttpResponse.json([])),
    http.get(api('/users/me/exports'), () => HttpResponse.json([])),
    http.get(api('/notifications/prefs'), () =>
      HttpResponse.json({
        email: false, push: false, times: { checkin: '21:00', weekly: '18:00' }, weekly_day: 6,
        quiet_start: null, quiet_end: null, kinds: [{ kind: 'checkin', label: 'Check-in reminder' }],
      }),
    ),
  )
  return renderRoutes(
    [
      { path: '/settings', element: <SettingsPage /> },
      { path: '/login', element: <Landing name="login" /> },
    ],
    path,
  )
}

describe('SettingsPage', () => {
  it('has the eight sections', async () => {
    setup()
    expect(await screen.findByRole('heading', { name: 'Settings', level: 1 })).toBeInTheDocument()
    for (const name of [
      'Profile',
      'Email',
      'Password',
      'Connected accounts',
      'Sessions',
      'Notifications',
      'Your data',
      'Delete account',
    ]) {
      expect(await screen.findByRole('region', { name })).toBeInTheDocument()
    }
  })

  it('saves the profile', async () => {
    let body: unknown
    server.use(
      http.patch(api('/users/me'), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ ...testUser, display_name: 'Ada T' })
      }),
    )
    const { user } = setup()
    const profile = await screen.findByRole('region', { name: 'Profile' })
    const name = within(profile).getByLabelText('Name')
    await user.clear(name)
    await user.type(name, 'Ada T')
    await user.click(within(profile).getByRole('button', { name: 'Save profile' }))
    expect(await within(profile).findByText('Saved')).toBeInTheDocument()
    expect(body).toEqual({ display_name: 'Ada T', timezone: 'Europe/Berlin' })
  })

  it('shows the address and whether it is confirmed', async () => {
    setup('/settings', { ...testUser, email_verified: false })
    const email = await screen.findByRole('region', { name: 'Email' })
    expect(within(email).getByText('ada@example.com')).toBeInTheDocument()
    expect(within(email).getByText('Not confirmed')).toBeInTheDocument()
  })

  it('resends the confirmation link', async () => {
    server.use(http.post(api('/auth/verify/resend'), () => HttpResponse.json({ status: 'sent' }, { status: 202 })))
    const { user } = setup('/settings', { ...testUser, email_verified: false })
    const email = await screen.findByRole('region', { name: 'Email' })
    await user.click(within(email).getByRole('button', { name: 'Resend link' }))
    expect(await within(email).findByText(/sent\. check your inbox/i)).toBeInTheDocument()
  })

  it('changes the email with the password', async () => {
    let body: unknown
    server.use(
      http.post(api('/users/me/email'), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ status: 'sent' }, { status: 202 })
      }),
    )
    const { user } = setup()
    const email = await screen.findByRole('region', { name: 'Email' })
    expect(within(email).getByText('Confirmed')).toBeInTheDocument()
    await user.type(within(email).getByLabelText('New email'), 'new@example.com')
    await user.type(within(email).getByLabelText('Password'), 'correct-horse-battery')
    await user.click(within(email).getByRole('button', { name: 'Send confirmation link' }))
    expect(await within(email).findByText(/check new@example.com for a link/i)).toBeInTheDocument()
    expect(body).toEqual({ new_email: 'new@example.com', password: 'correct-horse-battery' })
  })

  it('shows a wrong password next to the field', async () => {
    server.use(
      http.post(api('/users/me/email'), () =>
        apiError(422, 'validation_error', 'Password is incorrect', [
          { loc: ['body', 'password'], msg: 'Password is incorrect', type: 'value_error' },
        ]),
      ),
    )
    const { user } = setup()
    const email = await screen.findByRole('region', { name: 'Email' })
    await user.type(within(email).getByLabelText('New email'), 'new@example.com')
    await user.type(within(email).getByLabelText('Password'), 'wrong-password-1')
    await user.click(within(email).getByRole('button', { name: 'Send confirmation link' }))
    expect(await within(email).findByText('Password is incorrect')).toBeInTheDocument()
  })

  it('changes the password', async () => {
    let body: unknown
    server.use(
      http.post(api('/users/me/password'), async ({ request }) => {
        body = await request.json()
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user } = setup()
    const password = await screen.findByRole('region', { name: 'Password' })
    await user.type(within(password).getByLabelText('Current password'), 'correct-horse-battery')
    await user.type(within(password).getByLabelText('New password'), 'brand-new-password-1')
    await user.click(within(password).getByRole('button', { name: 'Change password' }))
    expect(await within(password).findByText(/other sessions were signed out/i)).toBeInTheDocument()
    expect(body).toEqual({ current_password: 'correct-horse-battery', new_password: 'brand-new-password-1' })
  })

  it('sets a first password for a Google or Apple account', async () => {
    let body: unknown
    server.use(
      http.post(api('/users/me/password'), async ({ request }) => {
        body = await request.json()
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user } = setup('/settings', { ...testUser, has_password: false })
    const password = await screen.findByRole('region', { name: 'Password' })
    expect(within(password).queryByLabelText('Current password')).not.toBeInTheDocument()
    mockSignedIn({ ...testUser, has_password: true }) // what /users/me says once it is set
    await user.type(within(password).getByLabelText('New password'), 'first-password-1')
    await user.click(within(password).getByRole('button', { name: 'Set password' }))
    // Once /users/me reports the password, the form asks for it next time...
    expect(await within(password).findByLabelText('Current password')).toBeInTheDocument()
    // ...and the notice still describes what just happened.
    expect(within(password).getByText(/password saved/i)).toBeInTheDocument()
    expect(body).toEqual({ new_password: 'first-password-1' })
  })

  it('lists, connects and disconnects Google and Apple', async () => {
    mockProviders(['google', 'apple'])
    server.use(http.delete(api('/users/me/identities/google'), () => new HttpResponse(null, { status: 204 })))
    const { user } = setup()
    server.use(
      http.get(api('/users/me/identities'), () =>
        HttpResponse.json([{ provider: 'google', email: 'ada@gmail.com', created_at: '2026-12-01T10:00:00Z' }]),
      ),
    )
    const accounts = await screen.findByRole('region', { name: 'Connected accounts' })
    expect(await within(accounts).findByText(/connected as ada@gmail.com/i)).toBeInTheDocument()
    expect(within(accounts).getByRole('link', { name: 'Connect Apple' })).toHaveAttribute(
      'href',
      '/api/auth/oauth/apple/start?intent=connect',
    )
    server.use(http.get(api('/users/me/identities'), () => HttpResponse.json([])))
    await user.click(within(accounts).getByRole('button', { name: 'Disconnect Google' }))
    expect(await within(accounts).findByRole('link', { name: 'Connect Google' })).toBeInTheDocument()
  })

  it('says when there is nothing to connect', async () => {
    setup()
    const accounts = await screen.findByRole('region', { name: 'Connected accounts' })
    expect(await within(accounts).findByText(/not available on this server/i)).toBeInTheDocument()
  })

  it('explains why the last way to sign in stays', async () => {
    mockProviders(['apple'])
    server.use(
      http.delete(api('/users/me/identities/apple'), () =>
        apiError(409, 'conflict', 'This is the only way you can sign in. Set a password first, then disconnect it.'),
      ),
    )
    const { user } = setup('/settings', { ...testUser, has_password: false })
    server.use(
      http.get(api('/users/me/identities'), () =>
        HttpResponse.json([{ provider: 'apple', email: null, created_at: '2026-12-01T10:00:00Z' }]),
      ),
    )
    const accounts = await screen.findByRole('region', { name: 'Connected accounts' })
    await user.click(await within(accounts).findByRole('button', { name: 'Disconnect Apple' }))
    expect(await within(accounts).findByText(/only way you can sign in/i)).toBeInTheDocument()
  })

  it('reports the result of connecting', async () => {
    mockProviders(['google'])
    setup('/settings?connected=google')
    expect(await screen.findByText('Google connected.')).toBeInTheDocument()
  })

  it('reports an account already used elsewhere', async () => {
    mockProviders(['google'])
    setup('/settings?error=already_linked')
    expect(await screen.findByText(/connected to another Wayfarer account/i)).toBeInTheDocument()
  })

  it('signs out everywhere', async () => {
    let called = false
    server.use(
      http.post(api('/auth/sessions/revoke'), () => {
        called = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user } = setup()
    const sessions = await screen.findByRole('region', { name: 'Sessions' })
    await user.click(within(sessions).getByRole('button', { name: 'Sign out everywhere' }))
    expect(await screen.findByText('landed on login')).toBeInTheDocument()
    expect(called).toBe(true)
  })
})
