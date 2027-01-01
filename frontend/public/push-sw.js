// Web push for Wayfarer. Imported by the Workbox service worker (workbox.importScripts).
// Payloads carry counts and fixed text only: {title, body, url, tag}. A tap opens `url`,
// which must stay inside the app.
/* eslint-disable no-restricted-globals */
const ICON = '/icons/icon-192.png'

function readPayload(event) {
  try {
    const data = event.data && event.data.json()
    if (data && typeof data.title === 'string') return data
  } catch {
    // fall through to the generic notification
  }
  return { title: 'Wayfarer', body: 'Open Wayfarer', url: '/today', tag: 'wayfarer' }
}

function inAppUrl(raw) {
  const origin = self.location.origin
  try {
    const url = new URL(raw || '/today', origin)
    if (url.origin === origin) return url.href
  } catch {
    // not a URL
  }
  return new URL('/today', origin).href
}

self.addEventListener('push', (event) => {
  const { title, body, url, tag } = readPayload(event)
  event.waitUntil(
    self.registration.showNotification(title, {
      body,
      tag,
      icon: ICON,
      badge: ICON,
      data: { url: url || '/today' },
    }),
  )
})

self.addEventListener('notificationclick', (event) => {
  event.notification.close()
  const target = inAppUrl(event.notification.data && event.notification.data.url)
  event.waitUntil(
    self.clients.matchAll({ type: 'window', includeUncontrolled: true }).then((windows) => {
      const open = windows.find((w) => w.url.startsWith(self.location.origin))
      if (open) return open.focus().then(() => open.navigate(target))
      return self.clients.openWindow(target)
    }),
  )
})
