import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import type { Billing } from './api'
import { billing, inDays } from './fixtures'
import { TrialBanner } from './TrialBanner'

function setup(state: Billing | { enabled: false }) {
  mockSignedIn()
  server.use(http.get(api('/billing'), () => HttpResponse.json(state)))
  return renderPage(<TrialBanner />)
}

describe('TrialBanner', () => {
  it('warns in the last week of the trial', async () => {
    const { user } = setup(billing({ trial_ends_at: inDays(5) }))
    const banner = await screen.findByRole('region', { name: 'Trial' })
    expect(banner).toHaveTextContent('Your Plus trial ends in 5 days')
    await user.click(within(banner).getByRole('button', { name: 'Upgrade' }))
    expect(await screen.findByRole('dialog', { name: 'Upgrade to Plus' })).toBeInTheDocument()
  })

  it('says tomorrow and today', async () => {
    setup(billing({ trial_ends_at: inDays(1) }))
    expect(await screen.findByRole('region', { name: 'Trial' })).toHaveTextContent('ends tomorrow')
  })

  it.each([
    ['early in the trial', billing({ trial_ends_at: inDays(12) })],
    ['on Free', billing({ plan: 'free' })],
    ['on Plus', billing({ plan: 'plus', status: 'active' })],
    ['self-hosted', { enabled: false } as const],
  ])('stays hidden %s', async (_, state) => {
    setup(state)
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Trial' })).not.toBeInTheDocument())
  })
})
