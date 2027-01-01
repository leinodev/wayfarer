import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { formatDate } from '@/lib/format'
import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { AssetsTab } from './AssetsTab'
import { formatMoney } from './money'
import { ASSET_TYPES, makeFinAsset } from './testing'

const account = makeFinAsset({ name: 'Main account' })
const flat = makeFinAsset({
  type: 'real_estate',
  name: 'Flat',
  value: 250000,
  value_on: '2026-01-15',
  value_base: 250000,
  details: { kind: 'Flat' },
  items: [
    { id: 'rent-in', kind: 'income', title: 'Tenant rent', frequency: 'monthly', monthly_base: 900 },
    { id: 'repairs', kind: 'expense', title: 'Repairs', frequency: 'once', monthly_base: null },
  ],
  monthly_income_base: 900,
  monthly_expense_base: 600,
  monthly_net_base: 300,
})
const mortgage = makeFinAsset({ type: 'mortgage', liability: true, name: 'Mortgage', value: 180000, value_base: 180000 })

const netWorth = {
  base_currency: 'EUR',
  assets: 250000,
  liabilities: 180000,
  net: 70000,
  unvalued: 1,
  warnings: [],
  history: Array.from({ length: 13 }, (_, i) => ({ date: `2026-${String((i % 12) + 1).padStart(2, '0')}-01`, net: 60000 + i * 1000 })),
}

type Sent = { url: string; method: string; body: unknown }

function setup(props: Parameters<typeof AssetsTab>[0] = {}) {
  mockSignedIn()
  const sent: Sent[] = []
  const record = async ({ request }: { request: Request }) => {
    sent.push({ url: new URL(request.url).pathname, method: request.method, body: await request.json().catch(() => null) })
  }
  server.use(
    http.get(api('/finances/assets'), () => HttpResponse.json([account, flat, mortgage])),
    http.get(api('/finances/net-worth'), () => HttpResponse.json(netWorth)),
    http.get(api('/finances/asset-types'), () => HttpResponse.json(ASSET_TYPES)),
    http.get(api('/finances/currencies'), () => HttpResponse.json(['EUR', 'GEL'])),
    http.get(api('/finances/settings'), () => HttpResponse.json({ base_currency: 'EUR' })),
    http.get(api('/goals'), () => HttpResponse.json([])),
    http.get(api(`/finances/assets/${flat.id}`), () => HttpResponse.json(flat)),
    http.get(api(`/finances/assets/${flat.id}/valuations`), () =>
      HttpResponse.json([
        { id: 'v2', valued_on: '2026-01-15', value: 250000 },
        { id: 'v1', valued_on: '2025-01-15', value: 230000 },
      ]),
    ),
    http.post(api('/finances/assets'), async (info) => {
      await record(info)
      return HttpResponse.json(flat, { status: 201 })
    }),
    http.patch(api('/finances/assets/:id'), async (info) => {
      await record(info)
      return HttpResponse.json(flat)
    }),
    http.delete(api('/finances/assets/:id/valuations/:vid'), async (info) => {
      await record(info)
      return new HttpResponse(null, { status: 204 })
    }),
  )
  return { ...renderPage(<AssetsTab {...props} />, '/finances'), sent }
}

describe('AssetsTab', () => {
  it('sums up net worth apart from incomes and expenses', async () => {
    setup()
    const summary = await screen.findByRole('region', { name: 'Net worth' })
    expect(within(summary).getByText(formatMoney(250000, 'EUR'))).toBeInTheDocument()
    expect(within(summary).getByText(formatMoney(180000, 'EUR'))).toBeInTheDocument()
    expect(within(summary).getByText(formatMoney(70000, 'EUR'))).toBeInTheDocument()
    expect(within(summary).getByText('1 without a value')).toBeInTheDocument()
    expect(within(summary).getByText(/not counted in your incomes and expenses/i)).toBeInTheDocument()
    expect(within(summary).getByRole('img', { name: 'Net worth over the last 12 months' })).toBeInTheDocument()
  })

  it('lists what you own and what you owe separately', async () => {
    setup()
    const owned = await screen.findByRole('region', { name: 'Assets' })
    const accountRow = within(owned).getByRole('listitem', { name: 'Main account' })
    expect(accountRow).toHaveTextContent('Current account')
    expect(accountRow).toHaveTextContent('No value')
    const flatRow = within(owned).getByRole('listitem', { name: 'Flat' })
    expect(flatRow).toHaveTextContent(formatMoney(250000, 'EUR'))
    expect(flatRow).toHaveTextContent(`+${formatMoney(300, 'EUR')} / month`)
    const owed = screen.getByRole('region', { name: 'Liabilities' })
    expect(within(owed).getByRole('listitem', { name: 'Mortgage' })).toHaveTextContent(formatMoney(180000, 'EUR'))
    expect(within(owed).queryByText('Flat')).not.toBeInTheDocument()
  })

  it('creates an asset without a value, with the fields of its type', async () => {
    const { user, sent } = setup()
    await user.click(await screen.findByRole('button', { name: 'New asset' }))
    const dialog = await screen.findByRole('dialog', { name: 'New asset' })
    await vi.waitFor(() => expect(within(dialog).getByLabelText('Type')).toHaveValue('current_account'))
    await user.selectOptions(within(dialog).getByLabelText('Type'), 'real_estate')
    expect(within(dialog).queryByLabelText('Last 4 digits')).not.toBeInTheDocument()
    await user.selectOptions(within(dialog).getByLabelText('Kind'), 'Flat')
    await user.type(within(dialog).getByLabelText('Name'), 'Flat')
    expect(within(dialog).getByLabelText('Value')).toHaveValue('')
    await user.click(within(dialog).getByRole('button', { name: 'Create asset' }))
    await vi.waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0]).toMatchObject({
      url: '/api/finances/assets',
      method: 'POST',
      body: { type: 'real_estate', name: 'Flat', currency: 'EUR', value: null, details: { kind: 'Flat' } },
    })
  })

  it('refuses a full account number before sending', async () => {
    const { user, sent } = setup()
    await user.click(await screen.findByRole('button', { name: 'New asset' }))
    const dialog = await screen.findByRole('dialog', { name: 'New asset' })
    await user.type(within(dialog).getByLabelText('Name'), 'Main account')
    await user.type(await within(dialog).findByLabelText('Last 4 digits'), 'GE29NB0000000101904917')
    await user.click(within(dialog).getByRole('button', { name: 'Create asset' }))
    expect(await within(dialog).findByText('Only the last four digits, never the full number')).toBeInTheDocument()
    expect(sent).toEqual([])
  })

  it('shows value history and what the asset generates when editing', async () => {
    const { user, sent } = setup()
    await user.click(await screen.findByRole('button', { name: 'Flat' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit asset' })
    const history = await within(dialog).findByRole('region', { name: 'Value history' })
    expect(within(history).getAllByRole('listitem')).toHaveLength(2)
    expect(within(history).getByText(formatMoney(230000, 'EUR'))).toBeInTheDocument()
    const generates = within(dialog).getByRole('region', { name: 'Generates' })
    expect(within(generates).getByRole('link', { name: 'Tenant rent' })).toHaveAttribute('href', '/finances?tab=items&item=rent-in')
    expect(generates).toHaveTextContent(`+${formatMoney(300, 'EUR')} / month`)
    await user.click(within(history).getByRole('button', { name: `Delete value from ${formatDate('2025-01-15')}` }))
    await vi.waitFor(() => expect(sent.some((s) => s.method === 'DELETE' && s.url.endsWith('/valuations/v1'))).toBe(true))
  })

  it('records a new value when the value changes', async () => {
    const { user, sent } = setup()
    await user.click(await screen.findByRole('button', { name: 'Flat' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit asset' })
    const value = within(dialog).getByLabelText('Value')
    expect(value).toHaveValue('250000')
    await user.clear(value)
    await user.type(value, '260000')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    await vi.waitFor(() => expect(sent.some((s) => s.method === 'PATCH')).toBe(true))
    const patch = sent.find((s) => s.method === 'PATCH')
    expect(patch?.body).toMatchObject({ value: '260000' })
  })

  it('opens an asset named in the URL', async () => {
    setup({ openAssetId: flat.id, onOpenAsset: vi.fn() })
    const dialog = await screen.findByRole('dialog', { name: 'Edit asset' })
    expect(within(dialog).getByLabelText('Name')).toHaveValue('Flat')
  })

  it('says when there is nothing yet', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/finances/assets'), () => HttpResponse.json([])),
      http.get(api('/finances/net-worth'), () =>
        HttpResponse.json({ ...netWorth, assets: 0, liabilities: 0, net: 0, unvalued: 0, history: [] }),
      ),
      http.get(api('/finances/settings'), () => HttpResponse.json({ base_currency: 'EUR' })),
    )
    renderPage(<AssetsTab />, '/finances')
    expect(await screen.findByText('No assets yet')).toBeInTheDocument()
  })
})
