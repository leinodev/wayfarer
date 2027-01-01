import type { Billing } from './api'

const DAY = 86_400_000

export function billing(overrides: Partial<Billing> = {}): Billing {
  return {
    enabled: true,
    plan: 'trial',
    status: null,
    trial_ends_at: new Date(Date.now() + 12 * DAY).toISOString(),
    current_period_end: null,
    cancel_at: null,
    limits: { open_goals: null, history_days: null, storage_mb: 10240 },
    usage: { open_goals: 3, storage_mb: 12 },
    founder: { remaining: 42, available: true },
    prices: { plus_monthly: '€5', plus_yearly: '€39', founder_lifetime: '€99' },
    has_customer: false,
    ...overrides,
  }
}

export const inDays = (days: number) => new Date(Date.now() + days * DAY + 60_000).toISOString()
