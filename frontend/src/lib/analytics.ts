/**
 * Sign-up funnel counts through the operator's self-hosted Umami (cookieless, aggregate).
 *
 * Configured at runtime from /api/meta, so one image serves the hosted service (analytics on)
 * and self-hosters (off). Automatic page tracking stays off: app URLs contain ids. Only the
 * named events below are sent, never with personal data or anything a user typed.
 */
import type { Schemas } from '@/api/client'

export type FunnelEvent = 'signup-requested' | 'signup-completed' | 'onboarding-finished' | 'checkout-started'

type Umami = { track: (event: string) => void }

let configured = false

export function configureAnalytics(config: Schemas['AnalyticsOut'] | null | undefined) {
  if (configured || !config) return
  configured = true
  const script = document.createElement('script')
  script.defer = true
  script.src = config.script_url
  script.dataset.websiteId = config.website_id
  script.dataset.autoTrack = 'false'
  script.dataset.doNotTrack = 'true'
  document.head.append(script)
}

export function track(event: FunnelEvent) {
  const umami = (globalThis as { umami?: Umami }).umami
  try {
    umami?.track(event)
  } catch {
    // A blocked or broken analytics script must never break the app.
  }
}

/** Tests only: forget the script so each test starts clean. */
export function resetAnalyticsForTests() {
  configured = false
  for (const s of document.querySelectorAll('script[data-website-id]')) s.remove()
}
