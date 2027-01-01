import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { makeGoal } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { ItemDialog } from './ItemDialog'
import { makeFinAsset, makeFinCategory, makeFinField, makeFinItem, makeTripRef } from './testing'

const landlord = makeFinField({ label: 'Landlord' })
const contractEnd = makeFinField({ label: 'Contract end', type: 'date', required: true })
const housing = makeFinCategory({
  name: 'Housing',
  applies_to: 'expense',
  default_frequency: 'monthly',
  default_reminder_days: [10, 5],
  fields: [landlord, contractEnd],
})
const work = makeFinCategory({ name: 'Work', applies_to: 'income' })
const goal = makeGoal({ title: 'Own a flat' })
const flatAsset = makeFinAsset({ type: 'real_estate', name: 'Flat' })

function mockFinanceApi(items = [] as ReturnType<typeof makeFinItem>[]) {
  mockSignedIn()
  server.use(
    http.get(api('/finances/categories'), () => HttpResponse.json([housing, work])),
    http.get(api('/finances/currencies'), () => HttpResponse.json(['EUR', 'USD'])),
    http.get(api('/finances/settings'), () => HttpResponse.json({ base_currency: 'EUR' })),
    http.get(api('/finances/items'), () => HttpResponse.json(items)),
    http.get(api('/goals'), () => HttpResponse.json([goal])),
    http.get(api('/finances/assets'), () => HttpResponse.json([flatAsset])),
  )
}

function setup(item?: ReturnType<typeof makeFinItem>, items = [] as ReturnType<typeof makeFinItem>[]) {
  mockFinanceApi(items)
  const posted: { url: string; method: string; body: unknown }[] = []
  const record = async ({ request }: { request: Request }) => {
    posted.push({ url: new URL(request.url).pathname, method: request.method, body: await request.json().catch(() => null) })
  }
  const onClose = vi.fn()
  const view = renderPage(<ItemDialog open item={item} onClose={onClose} />)
  return { ...view, posted, record, onClose }
}

describe('ItemDialog', () => {
  it('prefills schedule defaults from a category and posts typed field values', async () => {
    const { user, posted, record, onClose } = setup()
    server.use(
      http.post(api('/finances/items'), async (info) => {
        await record(info)
        return HttpResponse.json(makeFinItem(), { status: 201 })
      }),
    )
    await user.type(screen.getByLabelText('Title'), 'Rent')
    await user.type(screen.getByLabelText('Amount'), '950.50')
    expect(screen.queryByLabelText('Landlord')).not.toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: 'Work' })).not.toBeInTheDocument() // income only
    await user.click(await screen.findByRole('checkbox', { name: 'Housing' }))
    expect(screen.getByLabelText('Frequency')).toHaveValue('monthly')
    expect(screen.getByRole('button', { name: 'Remove reminder 10 days before' })).toBeInTheDocument()
    await user.type(screen.getByLabelText('Landlord'), 'Mrs Weber')
    await user.type(screen.getByLabelText('Contract end'), '2027-06-30')
    await user.selectOptions(screen.getByLabelText('Goal'), goal.id)
    await user.click(screen.getByRole('button', { name: 'Create item' }))
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(posted[0].body).toMatchObject({
      kind: 'expense',
      title: 'Rent',
      amount: '950.50',
      currency: 'EUR',
      frequency: 'monthly',
      reminder_days: [10, 5],
      goal_id: goal.id,
      category_ids: [housing.id],
      field_values: { [landlord.id]: 'Mrs Weber', [contractEnd.id]: '2027-06-30' },
    })
  })

  it('shows a missing custom field reported by the server on that field', async () => {
    const { user } = setup()
    server.use(
      http.post(api('/finances/items'), () =>
        apiError(422, 'validation_error', 'Invalid item', [
          { loc: ['body', 'field_values', contractEnd.id], msg: 'Contract end is required', type: 'value_error' },
        ]),
      ),
    )
    await user.type(screen.getByLabelText('Title'), 'Rent')
    await user.type(screen.getByLabelText('Amount'), '900')
    await user.click(await screen.findByRole('checkbox', { name: 'Housing' }))
    await user.click(screen.getByRole('button', { name: 'Create item' }))
    expect(await screen.findByText('Contract end is required')).toBeInTheDocument()
    expect(screen.getByLabelText('Contract end')).toHaveAttribute('aria-invalid', 'true')
  })

  it('checks the basics before sending', async () => {
    const { user, posted } = setup()
    await user.click(screen.getByRole('button', { name: 'Create item' }))
    expect(screen.getByText('Give it a title')).toBeInTheDocument()
    expect(screen.getByText('Enter an amount above zero')).toBeInTheDocument()
    expect(posted).toEqual([])
  })

  it('adds and removes funding connections of an existing item', async () => {
    const salary = makeFinItem({ kind: 'income', title: 'Salary' })
    const freelance = makeFinItem({ kind: 'income', title: 'Freelance' })
    const rent = makeFinItem({
      title: 'Rent',
      funded_by: [{ link_id: 'link-1', id: salary.id, title: 'Salary', share_pct: null, amount: null }],
    })
    const { user, posted, record } = setup(rent, [salary, freelance])
    server.use(
      http.get(api(`/finances/items/${rent.id}`), () => HttpResponse.json(rent)),
      http.post(api('/finances/links'), async (info) => {
        await record(info)
        return HttpResponse.json({}, { status: 201 })
      }),
      http.delete(api('/finances/links/link-1'), async (info) => {
        await record(info)
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const links = await screen.findByRole('region', { name: 'Funded by' })
    expect(within(links).getByText('Salary')).toBeInTheDocument()
    await user.click(within(links).getByRole('button', { name: 'Remove Salary' }))
    await user.selectOptions(within(links).getByLabelText('Connect'), freelance.id)
    await user.type(within(links).getByLabelText('Share %'), '50')
    await user.click(within(links).getByRole('button', { name: 'Add' }))
    await vi.waitFor(() => expect(posted).toHaveLength(2))
    expect(posted).toContainEqual({ url: '/api/finances/links/link-1', method: 'DELETE', body: null })
    expect(posted).toContainEqual({
      url: '/api/finances/links',
      method: 'POST',
      body: { income_id: freelance.id, expense_id: rent.id, share_pct: '50' },
    })
  })
})

describe('ItemDialog editing', () => {
  it('saves changes to an existing item with PATCH and keeps reminders in order', async () => {
    const rent = makeFinItem({ title: 'Rent', reminder_days: [5], categories: [{ id: housing.id, name: 'Housing', color: 'sky' }] })
    const { user, posted, record, onClose } = setup(rent)
    server.use(
      http.get(api(`/finances/items/${rent.id}`), () => HttpResponse.json(rent)),
      http.patch(api(`/finances/items/${rent.id}`), async (info) => {
        await record(info)
        return HttpResponse.json(rent)
      }),
    )
    expect(screen.getByRole('dialog', { name: 'Edit item' })).toBeInTheDocument()
    await user.type(screen.getByLabelText('Days before'), '70')
    await user.click(screen.getByRole('button', { name: 'Add reminder' }))
    expect(screen.getByText('Use a whole number of days from 0 to 60')).toBeInTheDocument()
    await user.clear(screen.getByLabelText('Days before'))
    await user.type(screen.getByLabelText('Days before'), '10')
    await user.click(screen.getByRole('button', { name: 'Add reminder' }))
    expect(screen.queryByText('Use a whole number of days from 0 to 60')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Remove reminder 5 days before' }))
    await user.clear(screen.getByLabelText('Title'))
    await user.type(screen.getByLabelText('Title'), 'Flat rent')
    await user.click(screen.getByRole('button', { name: 'Save' }))
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(posted[0]).toMatchObject({ method: 'PATCH', body: { title: 'Flat rent', reminder_days: [10], category_ids: [housing.id] } })
  })

  it('asks for a frequency and shows a general server error', async () => {
    const { user } = setup()
    server.use(http.post(api('/finances/items'), () => apiError(409, 'conflict', 'Something clashed')))
    await user.type(screen.getByLabelText('Title'), 'Gift')
    await user.type(screen.getByLabelText('Amount'), '20')
    await user.click(screen.getByRole('button', { name: 'Create item' }))
    expect(screen.getByText('Choose how often')).toBeInTheDocument()
    await user.selectOptions(screen.getByLabelText('Frequency'), 'once')
    expect(screen.getByLabelText('Date')).toBeInTheDocument()
    expect(screen.queryByLabelText('Ends')).not.toBeInTheDocument()
    await user.click(within(screen.getByRole('group', { name: 'Kind' })).getByText('Income'))
    expect(screen.queryByText('Remind me (days before)')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Create item' }))
    expect(await screen.findByText('Something clashed')).toBeInTheDocument()
  })
})

describe('ItemDialog asset', () => {
  it('binds an item to the asset it comes from', async () => {
    const { user, posted, record, onClose } = setup()
    server.use(
      http.post(api('/finances/items'), async (info) => {
        await record(info)
        return HttpResponse.json(makeFinItem(), { status: 201 })
      }),
    )
    await user.click(screen.getByRole('radio', { name: 'Income' }))
    await user.type(screen.getByLabelText('Title'), 'Tenant rent')
    await user.type(screen.getByLabelText('Amount'), '900')
    await user.selectOptions(screen.getByLabelText('Frequency'), 'monthly')
    await user.selectOptions(await screen.findByLabelText('Comes from asset'), flatAsset.id)
    await user.click(screen.getByRole('button', { name: 'Create item' }))
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(posted[0].body).toMatchObject({ kind: 'income', asset_id: flatAsset.id })
  })

  it('shows the asset an existing item comes from', async () => {
    const rent = makeFinItem({
      kind: 'income',
      title: 'Tenant rent',
      asset_id: flatAsset.id,
      asset: { id: flatAsset.id, name: 'Flat', type: 'real_estate', liability: false },
    })
    setup(rent)
    await vi.waitFor(() => expect(screen.getByLabelText('Comes from asset')).toHaveValue(flatAsset.id))
  })

  describe('trips (when Travelling is on)', () => {
    const dubai = makeTripRef({ title: 'Dubai' })
    const lisbon = makeTripRef({ title: 'Lisbon', start_date: '2026-02-01', end_date: '2026-02-04' })

    function withModules(ids: string[]) {
      const seen: string[] = []
      server.use(
        http.get(api('/modules'), () => HttpResponse.json(ids.map((id) => ({ id, label: id })))),
        http.get(api('/finances/trips'), () => {
          seen.push('trips')
          return HttpResponse.json([dubai, lisbon])
        }),
      )
      return seen
    }

    it('binds a new item to the ticked trips', async () => {
      const { user, posted, record, onClose } = setup()
      withModules(['finances', 'travelling'])
      server.use(
        http.post(api('/finances/items'), async (info) => {
          await record(info)
          return HttpResponse.json(makeFinItem(), { status: 201 })
        }),
      )
      await user.type(screen.getByLabelText('Title'), 'Hotel')
      await user.type(screen.getByLabelText('Amount'), '820')
      await user.selectOptions(screen.getByLabelText('Frequency'), 'once')
      const trips = await screen.findByRole('group', { name: 'Trips' })
      await user.click(within(trips).getByRole('checkbox', { name: /Lisbon/ }))
      await user.click(within(trips).getByRole('checkbox', { name: /Dubai/ }))
      await screen.findByRole('checkbox', { name: 'Housing' })
      await user.click(screen.getByRole('button', { name: 'Create item' }))
      await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
      expect(posted[0].body).toMatchObject({ trip_ids: [dubai.id, lisbon.id] })
    })

    it("prefills an item's trips", async () => {
      setup(makeFinItem({ trips: [dubai] }))
      withModules(['finances', 'travelling'])
      const trips = await screen.findByRole('group', { name: 'Trips' })
      expect(await within(trips).findByRole('checkbox', { name: /Dubai/ })).toBeChecked()
      expect(within(trips).getByRole('checkbox', { name: /Lisbon/ })).not.toBeChecked()
    })

    it('asks for trips again each time it opens, so a trip made meanwhile is offered', async () => {
      mockFinanceApi()
      const seen = withModules(['finances', 'travelling'])
      function Reopen() {
        const [open, setOpen] = useState(true)
        return open ? (
          <ItemDialog open onClose={() => setOpen(false)} />
        ) : (
          <button type="button" onClick={() => setOpen(true)}>
            New item
          </button>
        )
      }
      const { user, queryClient } = renderPage(<Reopen />)
      // As in the app: data counts as fresh for a while (the test client refetches always).
      queryClient.setDefaultOptions({ queries: { retry: false, staleTime: 30_000 } })
      await screen.findByRole('group', { name: 'Trips' })
      expect(seen).toEqual(['trips'])
      await user.click(screen.getByRole('button', { name: 'Cancel' }))
      await user.click(await screen.findByRole('button', { name: 'New item' }))
      await screen.findByRole('group', { name: 'Trips' })
      await vi.waitFor(() => expect(seen).toEqual(['trips', 'trips']))
    })

    it('ticks the trips the item has now, even if the list it was opened from is behind', async () => {
      const stale = makeFinItem({ title: 'Hotel', trips: [] })
      mockFinanceApi([stale])
      withModules(['finances', 'travelling'])
      let saved: unknown
      server.use(
        http.get(api(`/finances/items/${stale.id}`), () => HttpResponse.json({ ...stale, trips: [dubai] })),
        http.patch(api(`/finances/items/${stale.id}`), async ({ request }) => {
          saved = await request.json()
          return HttpResponse.json({ ...stale, trips: [dubai] })
        }),
      )
      function Reopen() {
        const [open, setOpen] = useState(true)
        return open ? (
          <ItemDialog open item={stale} onClose={() => setOpen(false)} />
        ) : (
          <button type="button" onClick={() => setOpen(true)}>
            Open Hotel
          </button>
        )
      }
      const { user, queryClient } = renderPage(<Reopen />)
      const trips = await screen.findByRole('group', { name: 'Trips' })
      await vi.waitFor(() => expect(within(trips).getByRole('checkbox', { name: /Dubai/ })).toBeChecked())

      // Opened again within the app's freshness window: still asks for the item.
      await user.click(screen.getByRole('button', { name: 'Cancel' }))
      queryClient.setDefaultOptions({ queries: { retry: false, staleTime: 30_000 } })
      queryClient.setQueryData(['module', 'finances', 'item', stale.id], stale)
      await user.click(await screen.findByRole('button', { name: 'Open Hotel' }))
      const again = await screen.findByRole('group', { name: 'Trips' })
      await vi.waitFor(() => expect(within(again).getByRole('checkbox', { name: /Dubai/ })).toBeChecked())
      await user.click(screen.getByRole('button', { name: 'Save' }))
      await vi.waitFor(() => expect(saved).toMatchObject({ trip_ids: [dubai.id] }))
    })

    it("keeps the user's own trip ticks when the fresh item arrives", async () => {
      const item = makeFinItem({ title: 'Hotel', trips: [] })
      mockFinanceApi([item])
      withModules(['finances', 'travelling'])
      let release = () => {}
      const gate = new Promise<void>((r) => (release = r))
      server.use(
        http.get(api(`/finances/items/${item.id}`), async () => {
          await gate
          return HttpResponse.json({ ...item, trips: [dubai] })
        }),
      )
      const { user } = renderPage(<ItemDialog open item={item} onClose={() => {}} />)
      const trips = await screen.findByRole('group', { name: 'Trips' })
      await user.click(within(trips).getByRole('checkbox', { name: /Lisbon/ }))
      release()
      await new Promise((r) => setTimeout(r, 50))
      expect(within(trips).getByRole('checkbox', { name: /Lisbon/ })).toBeChecked()
      expect(within(trips).getByRole('checkbox', { name: /Dubai/ })).not.toBeChecked()
    })

    it('offers no trips and never asks for them when Travelling is off', async () => {
      const { user, posted, record, onClose } = setup()
      const seen = withModules(['finances'])
      server.use(
        http.post(api('/finances/items'), async (info) => {
          await record(info)
          return HttpResponse.json(makeFinItem(), { status: 201 })
        }),
      )
      await user.type(screen.getByLabelText('Title'), 'Hotel')
      await user.type(screen.getByLabelText('Amount'), '820')
      await user.selectOptions(screen.getByLabelText('Frequency'), 'once')
      await screen.findByRole('checkbox', { name: 'Housing' })
      await user.click(screen.getByRole('button', { name: 'Create item' }))
      await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
      expect(screen.queryByRole('group', { name: 'Trips' })).not.toBeInTheDocument()
      expect(seen).toEqual([])
      expect(posted[0].body).not.toHaveProperty('trip_ids')
    })
  })
})
