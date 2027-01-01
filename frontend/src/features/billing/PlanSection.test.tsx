import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { redirectTo } from '@/lib/redirect'
import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import type { Billing } from './api'
import { billing, inDays } from './fixtures'
import { PlanSection } from './PlanSection'

vi.mock('@/lib/redirect', () => ({ redirectTo: vi.fn() }))

function setup(state: Billing | { enabled: false }, path = '/settings') {
  mockSignedIn()
  const portal = vi.fn()
  server.use(
    http.get(api('/billing'), () => HttpResponse.json(state)),
    http.post(api('/billing/portal'), () => {
      portal()
      return HttpResponse.json({ url: 'https://billing.stripe.test/session' })
    }),
  )
  return { ...renderPage(<PlanSection />, '/settings', [], path), portal }
}

const region = () => screen.findByRole('region', { name: 'Plan' })

describe('PlanSection', () => {
  beforeEach(() => vi.mocked(redirectTo).mockReset())

  it('renders nothing when billing is off', async () => {
    setup({ enabled: false })
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Plan' })).not.toBeInTheDocument())
  })

  it('shows the trial and its end', async () => {
    setup(billing({ trial_ends_at: inDays(12) }))
    const section = await region()
    expect(within(section).getByText('Plus trial')).toBeInTheDocument()
    expect(within(section).getByText(/Trial ends in 12 days/)).toBeInTheDocument()
    expect(within(section).getByRole('button', { name: 'Upgrade' })).toBeInTheDocument()
  })

  it('shows Free usage against the limits', async () => {
    setup(
      billing({
        plan: 'free',
        limits: { open_goals: 10, history_days: 30, storage_mb: 100 },
        usage: { open_goals: 3, storage_mb: 12 },
      }),
    )
    const section = await region()
    expect(within(section).getByText('Free')).toBeInTheDocument()
    expect(within(section).getByText('3 of 10 open goals')).toBeInTheDocument()
    expect(within(section).getByText('12 of 100 MB of files')).toBeInTheDocument()
    expect(within(section).getByText('Insights use your last 30 days')).toBeInTheDocument()
  })

  it('opens the upgrade dialog', async () => {
    const { user } = setup(billing({ plan: 'free' }))
    await user.click(within(await region()).getByRole('button', { name: 'Upgrade' }))
    expect(await screen.findByRole('dialog', { name: 'Upgrade to Plus' })).toBeInTheDocument()
  })

  it('Plus: renewal date and the Stripe portal', async () => {
    const { user, portal } = setup(
      billing({ plan: 'plus', status: 'active', current_period_end: '2027-01-15T10:00:00Z', has_customer: true }),
    )
    const section = await region()
    expect(within(section).getByText('Plus')).toBeInTheDocument()
    expect(within(section).getByText(/Renews on 15 January 2027/)).toBeInTheDocument()
    expect(within(section).queryByRole('button', { name: 'Upgrade' })).not.toBeInTheDocument()
    await user.click(within(section).getByRole('button', { name: 'Manage billing' }))
    await waitFor(() => expect(redirectTo).toHaveBeenCalledWith('https://billing.stripe.test/session'))
    expect(portal).toHaveBeenCalledOnce()
  })

  it('Plus that is cancelled says when it ends', async () => {
    setup(billing({ plan: 'plus', status: 'active', cancel_at: '2027-01-01T10:00:00Z', has_customer: true }))
    expect(within(await region()).getByText(/Ends on 1 January 2027/)).toBeInTheDocument()
  })

  it('a failed payment asks for a new card', async () => {
    setup(billing({ plan: 'plus', status: 'past_due', has_customer: true }))
    const section = await region()
    expect(within(section).getByRole('alert')).toHaveTextContent('Your last payment failed')
    expect(within(section).getByRole('button', { name: 'Manage billing' })).toBeInTheDocument()
  })

  it('founders keep Plus for life', async () => {
    setup(billing({ plan: 'founder', status: 'active', has_customer: true }))
    const section = await region()
    expect(within(section).getByText('Founder: Plus for life')).toBeInTheDocument()
    expect(within(section).queryByRole('button', { name: 'Upgrade' })).not.toBeInTheDocument()
  })

  it('thanks the user back from checkout', async () => {
    setup(billing({ plan: 'plus', status: 'active', has_customer: true }), '/settings?billing=success')
    expect(await within(await region()).findByRole('status')).toHaveTextContent('Thanks! Plus is active.')
  })
})
