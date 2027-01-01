import { http, HttpResponse, type JsonBodyType } from 'msw'
import { setupServer } from 'msw/node'

export const api = (path: string) => `*/api${path}`

// Modules are off unless a test says otherwise, so core tests never see one. /meta answers like
// a development server: no source link, no Google or Apple sign-in.
export const server = setupServer(
  http.get(api('/modules'), () => HttpResponse.json([])),
  http.get(api('/meta'), () => HttpResponse.json({ version: 'dev', source_url: '', sign_in_providers: [] })),
  // No sample data and no insights yet, unless a test says otherwise.
  http.get(api('/demo'), () => HttpResponse.json({ active: false })),
  // Self-hosted by default: no billing UI anywhere.
  http.get(api('/billing'), () => HttpResponse.json({ enabled: false })),
  http.get(api('/insights'), () =>
    HttpResponse.json({ window_days: 90, logged_days: 0, checkin_days: 0, insights: [], locked: [] }),
  ),
)

export function apiError(status: number, code: string, message: string, details: JsonBodyType = null) {
  return HttpResponse.json({ error: { code, message, details } }, { status })
}

export const testUser = {
  id: '00000000-0000-4000-8000-000000000001',
  email: 'ada@example.com',
  display_name: 'Ada',
  timezone: 'Europe/Berlin',
  email_verified: true,
  has_password: true,
  deletion_scheduled_for: null as string | null,
  created_at: '2026-10-01T09:00:00Z',
  onboarded: true,
}

/** Signed-in session: GET /users/me returns the test user. */
export function mockSignedIn(user = testUser) {
  server.use(http.get(api('/users/me'), () => HttpResponse.json(user)))
}

/** No session: GET /users/me returns 401. */
export function mockSignedOut() {
  server.use(http.get(api('/users/me'), () => apiError(401, 'unauthorized', 'Not authenticated')))
}

/** /meta with Google and/or Apple sign-in enabled. */
/** Server facts (/api/meta) beyond the defaults, e.g. { invite_only: true }. */
export function mockMeta(extra: Record<string, unknown>) {
  server.use(
    http.get(api('/meta'), () =>
      HttpResponse.json({ version: 'dev', source_url: '', sign_in_providers: [], ...extra }),
    ),
  )
}

export function mockProviders(providers: string[]) {
  server.use(
    http.get(api('/meta'), () =>
      HttpResponse.json({ version: 'dev', source_url: '', sign_in_providers: providers }),
    ),
  )
}
