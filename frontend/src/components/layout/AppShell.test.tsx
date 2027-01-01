import { act, screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { makeGoal, makeGroup } from '@/test/fixtures'
import { api, mockMeta, mockSignedIn, server, testUser } from '@/test/server'
import { Landing, renderRoutes } from '@/test/utils'

import { AppShell } from './AppShell'

const routes = [
  {
    element: <AppShell />,
    children: [{ path: '/today', element: <Landing name="today" /> }],
  },
  { path: '/login', element: <Landing name="login" /> },
  { path: '/settings', element: <Landing name="settings" /> },
]

describe('AppShell', () => {
  afterEach(() => {
    vi.restoreAllMocks()
    // TanStack Query pauses every query while it believes the device is offline.
    window.dispatchEvent(new Event('online'))
  })

  it("says when the device is offline, and that changes won't save", async () => {
    mockSignedIn()
    renderRoutes(routes, '/today')
    await screen.findByText('landed on today')
    expect(screen.queryByText(/you're offline/i)).not.toBeInTheDocument()
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(false)
    act(() => window.dispatchEvent(new Event('offline')))
    expect(screen.getByRole('status')).toHaveTextContent("You're offline. Changes won't save until you're back online.")
    vi.spyOn(navigator, 'onLine', 'get').mockReturnValue(true)
    act(() => window.dispatchEvent(new Event('online')))
    expect(screen.queryByText(/you're offline/i)).not.toBeInTheDocument()
  })

  it('links to the feedback address during the beta', async () => {
    mockSignedIn()
    mockMeta({ feedback_url: 'mailto:feedback@example.com' })
    renderRoutes(routes, '/today')
    const links = await screen.findAllByRole('link', { name: 'Send feedback' })
    expect(links[0]).toHaveAttribute('href', 'mailto:feedback@example.com')
  })

  it('has no feedback link when none is configured', async () => {
    mockSignedIn()
    renderRoutes(routes, '/today')
    await screen.findByText('landed on today')
    expect(screen.queryByRole('link', { name: 'Send feedback' })).not.toBeInTheDocument()
  })

  it('renders primary navigation around the page', async () => {
    mockSignedIn()
    renderRoutes(routes, '/today')
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
    const nav = screen.getAllByRole('navigation', { name: /main/i })[0]
    for (const label of ['Today', 'Goals', 'Calendar', 'Graph', 'Artefacts', 'Check-in', 'Insights', 'Dashboard']) {
      expect(within(nav).getByRole('link', { name: label })).toBeInTheDocument()
    }
    expect(within(nav).getByRole('link', { name: 'Today' })).toHaveAttribute('aria-current', 'page')
  })

  it('keeps four destinations in the mobile bar and the rest under More', async () => {
    mockSignedIn()
    const { user } = renderRoutes(routes, '/today')
    await screen.findByText('landed on today')
    const bar = screen.getAllByRole('navigation', { name: /main/i })[1]
    expect(within(bar).getAllByRole('link').map((l) => l.textContent)).toEqual(['Today', 'Goals', 'Calendar', 'Graph'])
    const more = within(bar).getByRole('button', { name: 'More' })
    expect(more).toHaveAttribute('aria-expanded', 'false')
    await user.click(more)
    expect(more).toHaveAttribute('aria-expanded', 'true')
    expect(within(bar).getByRole('link', { name: 'Check-in' })).toBeInTheDocument()
    expect(within(bar).getByRole('link', { name: 'Artefacts' })).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(more).toHaveAttribute('aria-expanded', 'false')
  })

  it('shows who is signed in', async () => {
    mockSignedIn()
    renderRoutes(routes, '/today')
    expect(await screen.findByText('Ada')).toBeInTheDocument()
  })

  it('opens quick logging from anywhere', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/groups'), () => HttpResponse.json([])),
      http.get(api('/goals'), () => HttpResponse.json([])),
    )
    const { user } = renderRoutes(routes, '/today')
    await user.click(await screen.findByRole('button', { name: 'Log progress' }))
    expect(screen.getByRole('dialog', { name: 'Log progress' })).toBeInTheDocument()
  })

  it('logs against the goal being viewed', async () => {
    mockSignedIn()
    const group = makeGroup()
    const goal = makeGoal({ title: 'Workout', group_id: group.id })
    server.use(
      http.get(api('/groups'), () => HttpResponse.json([group])),
      http.get(api('/goals'), () => HttpResponse.json([makeGoal({ group_id: group.id }), goal])),
    )
    const goalRoutes = [
      { element: <AppShell />, children: [{ path: '/goals/:goalId', element: <Landing name="goal" /> }] },
    ]
    const { user } = renderRoutes(goalRoutes, `/goals/${goal.id}`)
    await user.click(await screen.findByRole('button', { name: 'Log progress' }))
    expect(await screen.findByLabelText('Goal')).toHaveValue(goal.id)
  })

  it('signs out and returns to the login page', async () => {
    mockSignedIn()
    let loggedOut = false
    server.use(
      http.post(api('/auth/logout'), () => {
        loggedOut = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user } = renderRoutes(routes, '/today')
    await user.click(await screen.findByRole('button', { name: /sign out/i }))
    expect(await screen.findByText('landed on login')).toBeInTheDocument()
    expect(loggedOut).toBe(true)
  })

  it('offers the source code and licences in the sidebar and the More sheet', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/meta'), () =>
        HttpResponse.json({ version: 'abc123', source_url: 'https://code.example.test/wayfarer/tree/abc123' }),
      ),
    )
    const { user } = renderRoutes(routes, '/today')
    await screen.findByText('landed on today')
    const sidebar = screen.getByRole('complementary')
    await user.click(within(sidebar).getByRole('button', { name: 'Legal' }))
    const source = await within(sidebar).findByRole('link', { name: /source code/i })
    expect(source).toHaveAttribute('href', 'https://code.example.test/wayfarer/tree/abc123')
    expect(source).toHaveAttribute('target', '_blank')
    expect(source).toHaveAttribute('rel', expect.stringContaining('noopener'))
    expect(within(sidebar).getByRole('link', { name: 'Licences' })).toHaveAttribute('href', '/licences')

    const bar = screen.getAllByRole('navigation', { name: /main/i })[1]
    await user.click(within(bar).getByRole('button', { name: 'More' }))
    await user.click(within(bar).getByRole('button', { name: 'Legal' }))
    expect(within(bar).getByRole('link', { name: /source code/i })).toBeInTheDocument()
    expect(within(bar).getByRole('link', { name: 'Licences' })).toBeInTheDocument()
  })

  it('hides the source link when the server offers none', async () => {
    mockSignedIn()
    const { user } = renderRoutes(routes, '/today')
    await screen.findByText('landed on today')
    const sidebar = screen.getByRole('complementary')
    await user.click(within(sidebar).getByRole('button', { name: 'Legal' }))
    expect(await within(sidebar).findByRole('link', { name: 'Licences' })).toBeInTheDocument()
    expect(within(sidebar).queryByRole('link', { name: /source code/i })).not.toBeInTheDocument()
  })

  it('asks unconfirmed accounts to confirm their email', async () => {
    mockSignedIn({ ...testUser, email_verified: false })
    server.use(http.post(api('/auth/verify/resend'), () => HttpResponse.json({ status: 'sent' }, { status: 202 })))
    const { user } = renderRoutes(routes, '/today')
    const banner = await screen.findByRole('status', { name: 'Confirm your email' })
    expect(within(banner).getByText(/confirm your email address/i)).toBeInTheDocument()
    await user.click(within(banner).getByRole('button', { name: 'Resend link' }))
    expect(await within(banner).findByText(/sent\. check your inbox/i)).toBeInTheDocument()
  })

  it('shows no banner for confirmed accounts', async () => {
    mockSignedIn()
    renderRoutes(routes, '/today')
    await screen.findByText('landed on today')
    expect(screen.queryByRole('status', { name: 'Confirm your email' })).not.toBeInTheDocument()
  })

  it('links to Settings from the sidebar', async () => {
    mockSignedIn()
    renderRoutes(routes, '/today')
    await screen.findByText('landed on today')
    const sidebar = screen.getByRole('complementary')
    expect(within(sidebar).getByRole('link', { name: 'Settings' })).toHaveAttribute('href', '/settings')
  })

  it('puts Settings and Sign out in the mobile More sheet', async () => {
    mockSignedIn()
    server.use(http.post(api('/auth/logout'), () => new HttpResponse(null, { status: 204 })))
    const { user } = renderRoutes(routes, '/today')
    await screen.findByText('landed on today')
    const bar = screen.getAllByRole('navigation', { name: /main/i })[1]
    await user.click(within(bar).getByRole('button', { name: 'More' }))
    expect(within(bar).getByRole('link', { name: 'Settings' })).toHaveAttribute('href', '/settings')
    await user.click(within(bar).getByRole('button', { name: 'Sign out' }))
    expect(await screen.findByText('landed on login')).toBeInTheDocument()
  })
})

