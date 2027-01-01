import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { GoalMoney } from './GoalMoney'
import { formatMoney } from './money'
import { makeFinItem } from './testing'

describe('GoalMoney', () => {
  it('shows the items bound to a goal and their monthly net', async () => {
    mockSignedIn()
    const searches: string[] = []
    server.use(
      http.get(api('/finances/settings'), () => HttpResponse.json({ base_currency: 'EUR' })),
      http.get(api('/finances/items'), ({ request }) => {
        searches.push(new URL(request.url).search)
        return HttpResponse.json([
          makeFinItem({ title: 'Gym', amount: 40, monthly_base: 40 }),
          makeFinItem({ kind: 'income', title: 'Prize', amount: 100, frequency: 'once', monthly_base: null }),
        ])
      }),
    )
    renderPage(<GoalMoney goalId="g1" />)
    const card = await screen.findByRole('region', { name: 'Money' })
    expect(searches).toEqual(['?goal_id=g1'])
    expect(within(card).getByText('Gym')).toBeInTheDocument()
    expect(within(card).getByText('Prize')).toBeInTheDocument()
    expect(within(card).getByText(`−${formatMoney(40, 'EUR')} / month`)).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: 'Open in Finances' })).toHaveAttribute('href', '/finances?tab=items')
  })

  it('renders nothing when no item is bound', async () => {
    mockSignedIn()
    let asked = false
    server.use(
      http.get(api('/finances/settings'), () => HttpResponse.json({ base_currency: 'EUR' })),
      http.get(api('/finances/items'), () => {
        asked = true
        return HttpResponse.json([])
      }),
    )
    const { container } = renderPage(<GoalMoney goalId="g1" />)
    await vi.waitFor(() => expect(asked).toBe(true))
    expect(container).toBeEmptyDOMElement()
  })
})
