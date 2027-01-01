import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { makeTripMoney } from './testing'
import { TripMoney } from './TripMoney'
import { formatMoney } from './money'

const item = { id: 'i1', title: 'Hotel', kind: 'expense' as const, amount: 820, currency: 'EUR', frequency: 'once' as const, amount_base: 820 }

function setup(money: ReturnType<typeof makeTripMoney>, kind = 'travelling.trip') {
  mockSignedIn()
  let calls = 0
  server.use(
    http.get(api('/finances/trips/:id/money'), () => {
      calls++
      return HttpResponse.json(money)
    }),
  )
  const view = renderPage(<TripMoney kind={kind} entityId="t1" />)
  return { ...view, calls: () => calls }
}

describe('TripMoney (trip row panel)', () => {
  it('shows what the trip cost and earned in the base currency', async () => {
    setup(makeTripMoney({ spent: 1240, earned: 300, items: [item] }))
    expect(await screen.findByText(`Spent ${formatMoney(1240, 'EUR')} · Earned ${formatMoney(300, 'EUR')}`)).toBeInTheDocument()
  })

  it('says how many items have no exchange rate yet', async () => {
    setup(makeTripMoney({ spent: 10, missing_rates: 2, items: [item] }))
    expect(await screen.findByText(/· 2 without a rate/)).toBeInTheDocument()
  })

  it('stays hidden for a trip without money', async () => {
    const { calls } = setup(makeTripMoney())
    await new Promise((r) => setTimeout(r, 50))
    expect(calls()).toBe(1)
    expect(screen.queryByText(/Spent/)).not.toBeInTheDocument()
  })

  it('ignores entities that are not trips and asks nothing', async () => {
    const { calls } = setup(makeTripMoney({ items: [item] }), 'other.thing')
    await new Promise((r) => setTimeout(r, 50))
    expect(calls()).toBe(0)
    expect(screen.queryByText(/Spent/)).not.toBeInTheDocument()
  })
})
