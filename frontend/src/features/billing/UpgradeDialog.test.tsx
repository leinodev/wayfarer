import { screen, waitFor } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { redirectTo } from '@/lib/redirect'
import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import type { Billing } from './api'
import { billing } from './fixtures'
import { UpgradeDialog } from './UpgradeDialog'

vi.mock('@/lib/redirect', () => ({ redirectTo: vi.fn() }))

function setup(state: Billing = billing({ plan: 'free' }), reason?: string) {
  mockSignedIn()
  const bodies: unknown[] = []
  server.use(
    http.get(api('/billing'), () => HttpResponse.json(state)),
    http.post(api('/billing/checkout'), async ({ request }) => {
      bodies.push(await request.json())
      return HttpResponse.json({ url: 'https://checkout.stripe.test/cs_1' })
    }),
  )
  const onClose = vi.fn()
  return { ...renderPage(<UpgradeDialog open onClose={onClose} reason={reason} />), bodies, onClose }
}

describe('UpgradeDialog', () => {
  beforeEach(() => vi.mocked(redirectTo).mockReset())

  it('offers monthly, yearly and founder, yearly first choice', async () => {
    setup()
    const dialog = await screen.findByRole('dialog', { name: 'Upgrade to Plus' })
    expect(dialog).toHaveTextContent('No limits on goals, insight history or files.')
    expect(await screen.findByRole('radio', { name: /Monthly.*€5 a month/ })).not.toBeChecked()
    expect(screen.getByRole('radio', { name: /Yearly.*€39 a year/ })).toBeChecked()
    expect(screen.getByRole('radio', { name: /Founder.*€99 once.*42 left/ })).toBeInTheDocument()
  })

  it('shows why it opened', async () => {
    setup(undefined, 'The Free plan has room for 10 open goals.')
    expect(await screen.findByText('The Free plan has room for 10 open goals.')).toBeInTheDocument()
  })

  it('hides the founder offer when sold out', async () => {
    setup(billing({ plan: 'free', founder: { remaining: 0, available: false } }))
    await screen.findByRole('radio', { name: /Yearly/ })
    expect(screen.queryByRole('radio', { name: /Founder/ })).not.toBeInTheDocument()
  })

  it('goes to Stripe Checkout for the chosen plan', async () => {
    const { user, bodies } = setup()
    await user.click(await screen.findByRole('radio', { name: /Monthly/ }))
    await user.click(screen.getByRole('button', { name: 'Continue to payment' }))
    await waitFor(() => expect(redirectTo).toHaveBeenCalledWith('https://checkout.stripe.test/cs_1'))
    expect(bodies).toEqual([{ plan: 'plus_monthly' }])
  })

  it('shows a sold-out answer', async () => {
    const { user } = setup()
    server.use(
      http.post(api('/billing/checkout'), () =>
        HttpResponse.json(
          { error: { code: 'sold_out', message: 'Founder seats are sold out', details: null } },
          { status: 409 },
        ),
      ),
    )
    await user.click(await screen.findByRole('radio', { name: /Founder/ }))
    await user.click(screen.getByRole('button', { name: 'Continue to payment' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Founder seats are sold out')
    expect(redirectTo).not.toHaveBeenCalled()
  })
})
