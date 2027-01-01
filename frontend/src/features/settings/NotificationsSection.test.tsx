import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server, testUser } from '@/test/server'
import { renderPage } from '@/test/utils'

import { NotificationsSection } from './NotificationsSection'

const PREFS = {
  email: false,
  push: false,
  times: { checkin: '21:00', weekly: '18:00' },
  weekly_day: 6,
  quiet_start: null,
  quiet_end: null,
  kinds: [
    { kind: 'checkin', label: 'Check-in reminder' },
    { kind: 'habits', label: 'Habits due today' },
    { kind: 'weekly', label: 'Weekly review email' },
  ],
}
const IPHONE =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'

/** A browser that can do push: permission, a service worker and a push manager. */
function pushCapableBrowser(permission: NotificationPermission = 'granted') {
  const subscribe = vi.fn().mockResolvedValue({
    endpoint: 'https://push.example/device',
    toJSON: () => ({ endpoint: 'https://push.example/device', keys: { p256dh: 'BKey', auth: 'secret' } }),
  })
  const requestPermission = vi.fn().mockResolvedValue(permission)
  vi.stubGlobal('PushManager', class {})
  vi.stubGlobal('Notification', { permission: 'default', requestPermission })
  Object.defineProperty(navigator, 'serviceWorker', {
    configurable: true,
    value: { ready: Promise.resolve({ pushManager: { subscribe, getSubscription: vi.fn().mockResolvedValue(null) } }) },
  })
  return { subscribe, requestPermission }
}

function setup({ prefs = PREFS, user = testUser, pushKey = 'BPublicKey' as string | null } = {}) {
  mockSignedIn(user)
  const saved: unknown[] = []
  const subscriptions: unknown[] = []
  server.use(
    http.get(api('/meta'), () =>
      HttpResponse.json({ version: 'dev', source_url: '', sign_in_providers: [], push_public_key: pushKey }),
    ),
    http.get(api('/notifications/prefs'), () => HttpResponse.json(prefs)),
    http.put(api('/notifications/prefs'), async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>
      saved.push(body)
      return HttpResponse.json({ ...prefs, ...body })
    }),
    http.post(api('/notifications/push-subscriptions'), async ({ request }) => {
      subscriptions.push(await request.json())
      return new HttpResponse(null, { status: 204 })
    }),
  )
  return { ...renderPage(<NotificationsSection />, '/settings'), saved, subscriptions }
}

const region = () => screen.findByRole('region', { name: 'Notifications' })

describe('NotificationsSection', () => {
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
    // @ts-expect-error -- remove the stubbed service worker container again
    delete navigator.serviceWorker
  })

  it('shows the current times and days', async () => {
    setup()
    const section = await region()
    expect(await within(section).findByLabelText('Check-in reminder')).toHaveValue('21:00')
    expect(within(section).getByLabelText('Habits due today')).toHaveValue('')
    expect(within(section).getByLabelText('Weekly review day')).toHaveValue('6')
    expect(within(section).getByRole('checkbox', { name: 'Email' })).not.toBeChecked()
  })

  it('saves times, channels and quiet hours', async () => {
    const { user, saved } = setup()
    const section = await region()
    await user.click(await within(section).findByRole('checkbox', { name: 'Email' }))
    await user.clear(within(section).getByLabelText('Check-in reminder'))
    await user.type(within(section).getByLabelText('Check-in reminder'), '20:30')
    await user.type(within(section).getByLabelText('Habits due today'), '08:00')
    await user.type(within(section).getByLabelText('Quiet from'), '22:00')
    await user.type(within(section).getByLabelText('Quiet until'), '07:00')
    await user.click(within(section).getByRole('button', { name: 'Save notification settings' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    expect(saved[0]).toEqual({
      email: true,
      push: false,
      times: { checkin: '20:30', habits: '08:00', weekly: '18:00' },
      weekly_day: 6,
      quiet_start: '22:00',
      quiet_end: '07:00',
    })
    expect(await within(section).findByText('Saved')).toBeInTheDocument()
  })

  it('asks to confirm the email first', async () => {
    setup({ user: { ...testUser, email_verified: false } })
    const section = await region()
    expect(await within(section).findByRole('checkbox', { name: 'Email' })).toBeDisabled()
    expect(within(section).getByText(/confirm your email to get reminders by email/i)).toBeInTheDocument()
  })

  it('subscribes this device before turning push on', async () => {
    const { requestPermission, subscribe } = pushCapableBrowser()
    const { user, saved, subscriptions } = setup()
    const section = await region()
    await user.click(await within(section).findByRole('checkbox', { name: 'Push notifications on this device' }))
    await user.click(within(section).getByRole('button', { name: 'Save notification settings' }))
    await waitFor(() => expect(saved).toHaveLength(1))
    expect(requestPermission).toHaveBeenCalled()
    expect(subscribe).toHaveBeenCalledWith(expect.objectContaining({ userVisibleOnly: true }))
    expect(subscriptions).toEqual([{ endpoint: 'https://push.example/device', keys: { p256dh: 'BKey', auth: 'secret' } }])
    expect(saved[0]).toMatchObject({ push: true })
  })

  it('explains blocked notifications and keeps push off', async () => {
    pushCapableBrowser('denied')
    const { user, saved } = setup()
    const section = await region()
    await user.click(await within(section).findByRole('checkbox', { name: 'Push notifications on this device' }))
    await user.click(within(section).getByRole('button', { name: 'Save notification settings' }))
    expect(await within(section).findByText(/notifications are blocked for this site/i)).toBeInTheDocument()
    expect(saved).toEqual([])
  })

  it('says when this browser cannot do push', async () => {
    setup()
    const section = await region()
    expect(await within(section).findByText(/this browser can't show notifications/i)).toBeInTheDocument()
    expect(within(section).queryByRole('checkbox', { name: /push/i })).not.toBeInTheDocument()
  })

  it('tells iPhone users to install the app first', async () => {
    pushCapableBrowser()
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(IPHONE)
    setup()
    const section = await region()
    expect(await within(section).findByText(/add wayfarer to your home screen/i)).toBeInTheDocument()
  })

  it('says when the server has push switched off', async () => {
    pushCapableBrowser()
    setup({ pushKey: null })
    const section = await region()
    expect(await within(section).findByText(/push notifications aren't set up on this server/i)).toBeInTheDocument()
  })

  it('sends a test notification', async () => {
    let tested = false
    server.use(
      http.post(api('/notifications/test'), () => {
        tested = true
        return HttpResponse.json({ push: 1, email: true })
      }),
    )
    const { user } = setup({ prefs: { ...PREFS, email: true, push: true } })
    const section = await region()
    await user.click(await within(section).findByRole('button', { name: 'Send a test notification' }))
    expect(await within(section).findByText('Sent to 1 device and your email.')).toBeInTheDocument()
    expect(tested).toBe(true)
  })
})
