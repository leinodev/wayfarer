/** Web push in this browser: can it, and subscribing with the server's VAPID key. */
import { isIosSafari, isStandalone } from './pwa'

export type PushSupport = 'supported' | 'unsupported' | 'needs-install'

export function pushSupport(): PushSupport {
  const capable = 'serviceWorker' in navigator && 'PushManager' in window && 'Notification' in window
  // iOS only delivers web push to apps added to the home screen (iOS 16.4+).
  if (isIosSafari() && !isStandalone()) return 'needs-install'
  return capable ? 'supported' : 'unsupported'
}

function keyBytes(base64url: string): Uint8Array<ArrayBuffer> {
  const padded = base64url.replace(/-/g, '+').replace(/_/g, '/') + '='.repeat((4 - (base64url.length % 4)) % 4)
  const raw = atob(padded)
  const out = new Uint8Array(new ArrayBuffer(raw.length))
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i)
  return out
}

export class PushBlockedError extends Error {}

export type SubscriptionJson = { endpoint: string; keys: { p256dh: string; auth: string } }

/** The app's service worker. Dev builds have no Workbox worker, so register the push one alone. */
async function serviceWorker(): Promise<ServiceWorkerRegistration> {
  const container = navigator.serviceWorker
  if (import.meta.env.DEV && container.getRegistration && !(await container.getRegistration())) {
    await container.register('/push-sw.js')
  }
  return container.ready
}

/** Ask permission (needs a user gesture) and subscribe this browser. */
export async function subscribeThisDevice(publicKey: string): Promise<SubscriptionJson> {
  const permission = await Notification.requestPermission()
  if (permission !== 'granted') throw new PushBlockedError(permission)
  const registration = await serviceWorker()
  const existing = await registration.pushManager.getSubscription()
  const subscription =
    existing ??
    (await registration.pushManager.subscribe({ userVisibleOnly: true, applicationServerKey: keyBytes(publicKey) }))
  return subscription.toJSON() as SubscriptionJson
}
