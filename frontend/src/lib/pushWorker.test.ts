import { describe, expect, it, vi } from 'vitest'

import SOURCE from '../../public/push-sw.js?raw'

// public/push-sw.js is plain JavaScript the Workbox service worker imports (importScripts).
// Load it into a fake service-worker global and drive its event handlers.
const ORIGIN = 'https://app.test'

type Handler = (event: Record<string, unknown>) => void
type Win = { url: string; focus: () => Promise<unknown>; navigate: (u: string) => Promise<unknown> }

function worker(windows: Win[] = []) {
  const handlers: Record<string, Handler> = {}
  const self = {
    location: { origin: ORIGIN },
    addEventListener: (type: string, h: Handler) => (handlers[type] = h),
    registration: { showNotification: vi.fn().mockResolvedValue(undefined) },
    clients: {
      matchAll: vi.fn().mockResolvedValue(windows),
      openWindow: vi.fn().mockResolvedValue(undefined),
    },
  }
  new Function('self', SOURCE)(self)
  const fire = async (type: string, event: Record<string, unknown>) => {
    let pending: Promise<unknown> = Promise.resolve()
    handlers[type]({ ...event, waitUntil: (p: Promise<unknown>) => (pending = p) })
    await pending
  }
  return { self, fire }
}

describe('push-sw.js', () => {
  it('shows the pushed notification with the app icon', async () => {
    const { self, fire } = worker()
    const payload = { title: '1 habit due today', body: 'Tap to log it.', url: '/today', tag: 'habits' }
    await fire('push', { data: { json: () => payload } })
    expect(self.registration.showNotification).toHaveBeenCalledWith('1 habit due today', {
      body: 'Tap to log it.',
      tag: 'habits',
      icon: '/icons/icon-192.png',
      badge: '/icons/icon-192.png',
      data: { url: '/today' },
    })
  })

  it('falls back to a generic notification when the payload is unreadable', async () => {
    const { self, fire } = worker()
    const unreadable = () => {
      throw new Error('bad')
    }
    await fire('push', { data: { json: unreadable } })
    expect(self.registration.showNotification).toHaveBeenCalledWith(
      'Wayfarer',
      expect.objectContaining({ data: { url: '/today' } }),
    )
  })

  it('a tap focuses an open Wayfarer window and takes it to the page', async () => {
    const open = {
      url: `${ORIGIN}/goals`,
      focus: vi.fn().mockResolvedValue(undefined),
      navigate: vi.fn().mockResolvedValue(undefined),
    }
    const { self, fire } = worker([open])
    const close = vi.fn()
    await fire('notificationclick', { notification: { data: { url: '/checkin' }, close } })
    expect(close).toHaveBeenCalled()
    expect(open.navigate).toHaveBeenCalledWith(`${ORIGIN}/checkin`)
    expect(open.focus).toHaveBeenCalled()
    expect(self.clients.openWindow).not.toHaveBeenCalled()
  })

  it('opens a window when none is open, and never leaves the app origin', async () => {
    const { self, fire } = worker()
    await fire('notificationclick', { notification: { data: { url: 'https://evil.test/phish' }, close: vi.fn() } })
    expect(self.clients.openWindow).toHaveBeenCalledWith(`${ORIGIN}/today`)
  })
})
