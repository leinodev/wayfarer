import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, server } from '@/test/server'

import { calendarLayer } from './calendarLayer'
import { formatMoney } from './money'

describe('finance calendar layer', () => {
  it('maps calendar entries to signed, toned extras linking to the item', async () => {
    let search = ''
    server.use(
      http.get(api('/finances/calendar'), ({ request }) => {
        search = new URL(request.url).search
        return HttpResponse.json([
          { date: '2026-11-01', item_id: 'salary', kind: 'income', title: 'Salary', amount: 2400, currency: 'EUR', amount_base: 2400, status: 'upcoming' },
          { date: '2026-11-03', item_id: 'rent', kind: 'expense', title: 'Rent', amount: 900, currency: 'EUR', amount_base: 900, status: 'paid' },
        ])
      }),
    )
    const extras = await calendarLayer.fetch('2026-10-26', '2026-12-06')
    expect(search).toBe('?from=2026-10-26&to=2026-12-06')
    expect(calendarLayer.label).toBe('Money')
    expect(extras).toEqual([
      {
        id: 'salary:2026-11-01',
        date: '2026-11-01',
        label: 'Salary',
        detail: `+${formatMoney(2400, 'EUR')}`,
        tone: 'income',
        status: 'upcoming',
        href: '/finances?tab=items&item=salary',
      },
      {
        id: 'rent:2026-11-03',
        date: '2026-11-03',
        label: 'Rent',
        detail: `−${formatMoney(900, 'EUR')}`,
        tone: 'expense',
        status: 'paid',
        href: '/finances?tab=items&item=rent',
      },
    ])
  })
})
