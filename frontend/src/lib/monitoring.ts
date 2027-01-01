/**
 * Browser error monitoring through a self-hosted GlitchTip (Sentry-compatible).
 * Off unless VITE_SENTRY_DSN is set at build time.
 *
 * Nothing personal leaves the browser: the SDK's data collection is switched off, and
 * beforeSend / beforeBreadcrumb apply allow-lists again. Exception messages are dropped
 * (they can quote what the user typed); the type and stack trace stay.
 */
import * as Sentry from '@sentry/react'
import type { Breadcrumb, ErrorEvent, ExhaustiveDataCollection } from '@sentry/react'

const ALLOWED_HEADERS = ['user-agent', 'x-request-id']
const HTTP_DATA = ['method', 'url', 'status_code']
const DROPPED_CATEGORIES = new Set(['ui.input', 'ui.click', 'console'])

export const DATA_COLLECTION = {
  userInfo: false,
  cookies: false,
  httpHeaders: { request: { allow: ALLOWED_HEADERS }, response: false },
  httpBodies: [],
  urlQueryParams: false,
  graphQL: { document: false, variables: false },
  genAI: { inputs: false, outputs: false },
  mcp: { inputs: false, outputs: false },
  databaseQueryData: false,
  queues: false,
  stackFrameVariables: false,
  frameContextLines: 5,
} satisfies ExhaustiveDataCollection

function stripQuery(url: unknown): string {
  return String(url).split(/[?#]/, 1)[0]
}

export function beforeBreadcrumb(crumb: Breadcrumb): Breadcrumb | null {
  const category = crumb.category ?? ''
  if (DROPPED_CATEGORIES.has(category)) return null
  const data = crumb.data
  if (!data) return crumb
  if (category === 'fetch' || category === 'xhr') {
    const kept: Record<string, unknown> = {}
    for (const key of HTTP_DATA) {
      if (key in data) kept[key] = key === 'url' ? stripQuery(data[key]) : data[key]
    }
    return { ...crumb, data: kept }
  }
  if (category === 'navigation') {
    return { ...crumb, data: { from: stripQuery(data.from), to: stripQuery(data.to) } }
  }
  return { ...crumb, data: undefined }
}

export function beforeSend(event: ErrorEvent): ErrorEvent {
  const next: ErrorEvent = { ...event }
  if (event.request) {
    const headers = Object.fromEntries(
      Object.entries(event.request.headers ?? {}).filter(([k]) =>
        ALLOWED_HEADERS.includes(k.toLowerCase()),
      ),
    )
    next.request = {
      ...(event.request.url ? { url: stripQuery(event.request.url) } : {}),
      ...(event.request.method ? { method: event.request.method } : {}),
      headers,
    }
  }
  if (event.user) next.user = event.user.id === undefined ? {} : { id: event.user.id }
  if (event.exception?.values) {
    next.exception = {
      values: event.exception.values.map(({ value: _value, stacktrace, ...rest }) => ({
        ...rest,
        ...(stacktrace
          ? { stacktrace: { ...stacktrace, frames: stacktrace.frames?.map(({ vars: _vars, ...f }) => f) } }
          : {}),
      })),
    }
  }
  if (event.extra) delete next.extra
  if (event.breadcrumbs) {
    next.breadcrumbs = event.breadcrumbs
      .map((crumb) => beforeBreadcrumb(crumb))
      .filter((crumb): crumb is Breadcrumb => crumb !== null)
  }
  return next
}

export function initMonitoring(
  dsn: string | undefined = import.meta.env.VITE_SENTRY_DSN,
  release: string | undefined = import.meta.env.VITE_APP_VERSION,
): boolean {
  if (!dsn) return false
  Sentry.init({
    dsn,
    release,
    environment: import.meta.env.MODE,
    dataCollection: DATA_COLLECTION,
    beforeSend,
    beforeBreadcrumb,
  })
  return true
}
