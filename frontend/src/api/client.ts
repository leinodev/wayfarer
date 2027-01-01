import type { components } from './schema'

export type Schemas = components['schemas']

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: unknown

  constructor(status: number, code: string, message: string, details: unknown = null) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
    this.details = details
  }
}

type ErrorEnvelope = { error: { code: string; message: string; details: unknown } }

export type ApiOptions = Omit<RequestInit, 'body' | 'headers'> & {
  json?: unknown
  headers?: Record<string, string>
}

function isEnvelope(body: unknown): body is ErrorEnvelope {
  return typeof body === 'object' && body !== null && 'error' in body
}

function parse(text: string): unknown {
  try {
    return JSON.parse(text)
  } catch {
    return null
  }
}

export const PLAN_LIMIT_EVENT = 'wayfarer:plan-limit'

export async function api<T>(path: string, { json, headers, ...init }: ApiOptions = {}): Promise<T> {
  const url = new URL(`/api${path}`, window.location.origin)
  const res = await fetch(url, {
    credentials: 'include',
    ...init,
    headers: {
      Accept: 'application/json',
      ...(json !== undefined ? { 'Content-Type': 'application/json' } : {}),
      ...headers,
    },
    body: json !== undefined ? JSON.stringify(json) : undefined,
  })
  if (res.status === 204) return undefined as T

  const text = await res.text()
  const body = text ? parse(text) : null
  if (!res.ok) {
    const e = isEnvelope(body) ? body.error : null
    if (res.status === 402 && e?.code === 'plan_limit') {
      // Any request over a Free plan limit opens the upgrade prompt (PlanLimitDialog).
      window.dispatchEvent(new CustomEvent(PLAN_LIMIT_EVENT, { detail: { message: e.message } }))
    }
    throw new ApiError(
      res.status,
      e?.code ?? 'unknown',
      e?.message ?? (res.statusText || 'Request failed'),
      e?.details ?? null,
    )
  }
  return body as T
}

type ValidationDetail = { loc: (string | number)[]; msg: string }

/** Map a 422 response onto form fields: `{ email: "message", ... }`. */
export function fieldErrors(err: unknown): Record<string, string> {
  if (!(err instanceof ApiError) || err.status !== 422) return {}
  if (Array.isArray(err.details)) {
    const out: Record<string, string> = {}
    for (const d of err.details as ValidationDetail[]) {
      const field = d.loc.at(-1)
      if (typeof field === 'string') out[field] = d.msg
    }
    return out
  }
  const single = err.details as { field?: unknown } | null
  return typeof single?.field === 'string' ? { [single.field]: err.message } : {}
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message
  return 'Could not reach Wayfarer. Check your connection and try again.'
}
