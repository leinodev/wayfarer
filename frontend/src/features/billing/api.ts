import { useMutation, useQuery } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'
import { track } from '@/lib/analytics'
import { redirectTo } from '@/lib/redirect'

export type Billing = Schemas['BillingOut']
export type BillingState = Billing | Schemas['BillingOffOut']
export type PaidPlan = Schemas['CheckoutIn']['plan']

export const billingKey = ['billing'] as const

export function useBilling() {
  return useQuery({ queryKey: billingKey, queryFn: () => api<BillingState>('/billing') })
}

/** The billing state when billing is on; undefined while loading or when self-hosted. */
export function useBillingOn(): Billing | undefined {
  const { data } = useBilling()
  return data?.enabled ? data : undefined
}

export function useCheckout() {
  return useMutation({
    mutationFn: (plan: PaidPlan) =>
      api<Schemas['RedirectOut']>('/billing/checkout', { method: 'POST', json: { plan } }),
    onSuccess: ({ url }) => {
      track('checkout-started')
      redirectTo(url)
    },
  })
}

export function usePortal() {
  return useMutation({
    mutationFn: () => api<Schemas['RedirectOut']>('/billing/portal', { method: 'POST' }),
    onSuccess: ({ url }) => redirectTo(url),
  })
}

const DAY = 86_400_000

/** Whole days left until `iso` (less than a day: 0). */
export function daysUntil(iso: string, now = Date.now()): number {
  return Math.max(0, Math.floor((new Date(iso).getTime() - now) / DAY))
}

export function trialEndsText(days: number): string {
  if (days <= 0) return 'ends today'
  if (days === 1) return 'ends tomorrow'
  return `ends in ${days} days`
}

export function longDate(iso: string): string {
  return new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }).format(new Date(iso))
}
