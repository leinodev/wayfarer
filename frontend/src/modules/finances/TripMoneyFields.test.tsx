import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { useEffect, useRef } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { makeFinItem, makeTripMoney } from './testing'
import { TripMoneyFields } from './TripMoneyFields'

const hotel = makeFinItem({ title: 'Hotel', amount: 820, frequency: 'once' })
const perDiem = makeFinItem({ title: 'Per diem', kind: 'income', amount: 50, frequency: 'weekly' })
const old = makeFinItem({ title: 'Old', archived: true })

type Saver = (id: string) => Promise<void>

function Host({ kind = 'travelling.trip', entityId, onSaver }: { kind?: string; entityId?: string; onSaver: (s: Saver) => void }) {
  const savers = useRef<Saver[]>([])
  useEffect(() => {
    onSaver((id) => Promise.all(savers.current.map((s) => s(id))).then(() => {}))
  }, [onSaver])
  return (
    <TripMoneyFields
      kind={kind}
      entityId={entityId}
      registerSave={(save) => {
        savers.current.push(save)
        return () => {
          savers.current = savers.current.filter((s) => s !== save)
        }
      }}
    />
  )
}

function setup({ entityId, linked = [] as string[], kind }: { entityId?: string; linked?: string[]; kind?: string } = {}) {
  mockSignedIn()
  const puts: { url: string; body: unknown }[] = []
  const moneyReads: string[] = []
  server.use(
    http.get(api('/finances/items'), () => HttpResponse.json([hotel, perDiem, old])),
    http.get(api('/finances/trips/:id/money'), ({ params }) => {
      moneyReads.push(String(params.id))
      return HttpResponse.json(
        makeTripMoney({
          trip_id: String(params.id),
          items: [hotel, perDiem]
            .filter((i) => linked.includes(i.id))
            .map((i) => ({ id: i.id, title: i.title, kind: i.kind, amount: i.amount, currency: i.currency, frequency: i.frequency, amount_base: i.amount })),
        }),
      )
    }),
    http.put(api('/finances/trips/:id/items'), async ({ request, params }) => {
      puts.push({ url: `/finances/trips/${String(params.id)}/items`, body: await request.json() })
      return HttpResponse.json(makeTripMoney())
    }),
  )
  let save: Saver = async () => {}
  const view = renderPage(<Host kind={kind} entityId={entityId} onSaver={(s) => (save = s)} />)
  return { ...view, puts, moneyReads, save: (id: string) => save(id) }
}

describe('TripMoneyFields (trip dialog section)', () => {
  it('ignores entities that are not trips', async () => {
    setup({ kind: 'other.thing' })
    await new Promise((r) => setTimeout(r, 50))
    expect(screen.queryByRole('group', { name: 'Money' })).not.toBeInTheDocument()
  })

  it("offers the user's current incomes and expenses with their amounts", async () => {
    setup()
    const section = await screen.findByRole('group', { name: 'Money' })
    expect(await within(section).findByRole('checkbox', { name: 'Hotel' })).not.toBeChecked()
    expect(within(section).getByRole('checkbox', { name: 'Per diem' })).toBeInTheDocument()
    expect(within(section).queryByRole('checkbox', { name: 'Old' })).not.toBeInTheDocument()
    expect(section).toHaveTextContent('−')
    expect(section).toHaveTextContent('+')
  })

  it('binds the ticked items to a new trip once it is saved', async () => {
    const { user, puts, save } = setup()
    const section = await screen.findByRole('group', { name: 'Money' })
    await user.click(await within(section).findByRole('checkbox', { name: 'Per diem' }))
    await user.click(within(section).getByRole('checkbox', { name: 'Hotel' }))
    await save('trip-1')
    expect(puts).toEqual([{ url: '/finances/trips/trip-1/items', body: { item_ids: [hotel.id, perDiem.id] } }])
  })

  it('sends nothing for a new trip with nothing ticked', async () => {
    const { puts, save } = setup()
    await screen.findByRole('checkbox', { name: 'Hotel' })
    await save('trip-1')
    expect(puts).toEqual([])
  })

  it('prefills the items of an existing trip and saves only changes', async () => {
    const { user, puts, save } = setup({ entityId: 't1', linked: [hotel.id] })
    await vi.waitFor(() => expect(screen.getByRole('checkbox', { name: 'Hotel' })).toBeChecked())
    await save('t1')
    expect(puts).toEqual([])
    await user.click(screen.getByRole('checkbox', { name: 'Hotel' }))
    await save('t1')
    expect(puts).toEqual([{ url: '/finances/trips/t1/items', body: { item_ids: [] } }])
  })

  it("refreshes the trip's totals once the trip is saved, even with the same items (its dates may have changed)", async () => {
    const { moneyReads, save, puts } = setup({ entityId: 't1', linked: [hotel.id] })
    await vi.waitFor(() => expect(screen.getByRole('checkbox', { name: 'Hotel' })).toBeChecked())
    expect(moneyReads).toEqual(['t1'])
    await save('t1')
    expect(puts).toEqual([])
    await vi.waitFor(() => expect(moneyReads).toEqual(['t1', 't1']))
  })

  it('reports a failed save with the trip id only, and rethrows', async () => {
    const { user, save } = setup()
    server.use(http.put(api('/finances/trips/:id/items'), () => HttpResponse.json({ error: { code: 'x', message: 'no' } }, { status: 500 })))
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    await user.click(await screen.findByRole('checkbox', { name: 'Hotel' }))
    await expect(save('t9')).rejects.toBeTruthy()
    expect(warn).toHaveBeenCalledWith('finances: trip money not saved', { tripId: 't9' })
    warn.mockRestore()
  })
})
