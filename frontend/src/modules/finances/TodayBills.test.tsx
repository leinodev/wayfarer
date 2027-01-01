import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import type { FinReminder } from './api'
import { formatMoney } from './money'
import { TodayBills } from './TodayBills'

const reminder = (over: Partial<FinReminder>): FinReminder => ({
  item_id: 'rent',
  title: 'Rent',
  amount: 900,
  currency: 'EUR',
  amount_base: 900,
  occurs_on: '2026-11-23',
  days: 3,
  ...over,
})

describe('TodayBills', () => {
  it('lists bills with how soon they are due', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/finances/reminders'), () =>
        HttpResponse.json([
          reminder({ item_id: 'phone', title: 'Phone', days: -2, amount: 40, currency: 'USD' }),
          reminder({ item_id: 'gym', title: 'Gym', days: 0 }),
          reminder({ days: 3 }),
          reminder({ item_id: 'tax', title: 'Tax', days: 1 }),
        ]),
      ),
    )
    renderPage(<TodayBills />)
    const bills = await screen.findByRole('region', { name: 'Bills' })
    expect(within(bills).getByRole('listitem', { name: 'Phone' })).toHaveTextContent(`${formatMoney(40, 'USD')}overdue 2 days`)
    expect(within(bills).getByRole('listitem', { name: 'Gym' })).toHaveTextContent('due today')
    expect(within(bills).getByRole('listitem', { name: 'Rent' })).toHaveTextContent('due in 3 days')
    expect(within(bills).getByRole('listitem', { name: 'Tax' })).toHaveTextContent('due tomorrow')
  })

  it('marks a bill paid and drops it after the refetch', async () => {
    mockSignedIn()
    let paid = false
    const puts: { url: string; body: unknown }[] = []
    server.use(
      http.get(api('/finances/reminders'), () => HttpResponse.json(paid ? [] : [reminder({})])),
      http.put(api('/finances/items/rent/occurrences/2026-11-23'), async ({ request }) => {
        puts.push({ url: new URL(request.url).pathname, body: await request.json() })
        paid = true
        return HttpResponse.json({ item_id: 'rent', occurs_on: '2026-11-23', status: 'paid', actual_amount: null })
      }),
    )
    const { user } = renderPage(<TodayBills />)
    await user.click(await screen.findByRole('button', { name: 'Mark Rent paid' }))
    await vi.waitFor(() => expect(screen.queryByRole('region', { name: 'Bills' })).not.toBeInTheDocument())
    expect(puts).toEqual([{ url: '/api/finances/items/rent/occurrences/2026-11-23', body: { status: 'paid' } }])
  })

  it('renders nothing without reminders', async () => {
    mockSignedIn()
    let asked = false
    server.use(
      http.get(api('/finances/reminders'), () => {
        asked = true
        return HttpResponse.json([])
      }),
    )
    const { container } = renderPage(<TodayBills />)
    await vi.waitFor(() => expect(asked).toBe(true))
    expect(container).toBeEmptyDOMElement()
  })
})
