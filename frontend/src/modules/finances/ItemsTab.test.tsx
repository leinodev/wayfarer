import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { ItemsTab } from './ItemsTab'
import { makeFinCategory, makeFinItem } from './testing'

const salary = makeFinItem({ kind: 'income', title: 'Salary', amount: 2400, amount_base: 2400 })
const phone = makeFinItem({ title: 'Phone', amount: 25, currency: 'USD', amount_base: 23.1, frequency: 'monthly' })

function setup() {
  mockSignedIn()
  const searches: string[] = []
  server.use(
    http.get(api('/finances/items'), ({ request }) => {
      const search = new URL(request.url).search
      searches.push(search)
      return HttpResponse.json(search.includes('q=sal') ? [salary] : [salary, phone])
    }),
    http.get(api('/finances/categories'), () => HttpResponse.json([makeFinCategory()])),
    http.get(api('/finances/settings'), () => HttpResponse.json({ base_currency: 'EUR' })),
  )
  return { ...renderPage(<ItemsTab />, '/finances'), searches }
}

describe('ItemsTab', () => {
  it('groups items into income and expenses with their amounts', async () => {
    setup()
    const income = await screen.findByRole('region', { name: 'Income' })
    expect(within(income).getByText('Salary')).toBeInTheDocument()
    const expenses = screen.getByRole('region', { name: 'Expenses' })
    const phoneRow = within(expenses).getByRole('row', { name: /Phone/ })
    expect(phoneRow).toHaveTextContent('$25.00')
    expect(phoneRow).toHaveTextContent('Monthly')
  })

  it('searches by title', async () => {
    const { user, searches } = setup()
    await screen.findByText('Phone')
    await user.type(screen.getByLabelText('Search'), 'sal')
    await vi.waitFor(() => expect(searches.some((s) => s.includes('q=sal'))).toBe(true))
    await vi.waitFor(() => expect(screen.queryByText('Phone')).not.toBeInTheDocument())
  })

  it('opens the dialog for a new item', async () => {
    const { user } = setup()
    server.use(
      http.get(api('/finances/currencies'), () => HttpResponse.json(['EUR'])),
      http.get(api('/goals'), () => HttpResponse.json([])),
    )
    await user.click(await screen.findByRole('button', { name: 'New item' }))
    expect(screen.getByRole('dialog', { name: 'New item' })).toBeInTheDocument()
  })
})

describe('ItemsTab deep link', () => {
  it('opens an item named in the URL even when the list does not include it', async () => {
    mockSignedIn()
    const hidden = makeFinItem({ title: 'Archived rent' })
    server.use(
      http.get(api('/finances/items'), () => HttpResponse.json([])),
      http.get(api(`/finances/items/${hidden.id}`), () => HttpResponse.json(hidden)),
      http.get(api('/finances/categories'), () => HttpResponse.json([])),
      http.get(api('/finances/settings'), () => HttpResponse.json({ base_currency: 'EUR' })),
      http.get(api('/finances/currencies'), () => HttpResponse.json(['EUR'])),
      http.get(api('/goals'), () => HttpResponse.json([])),
    )
    renderPage(<ItemsTab openItemId={hidden.id} onOpenItem={vi.fn()} />, '/finances')
    const dialog = await screen.findByRole('dialog', { name: 'Edit item' })
    expect(within(dialog).getByLabelText('Title')).toHaveValue('Archived rent')
  })
})

describe('ItemsTab more', () => {
  it('opens an item from its row and filters by kind', async () => {
    const { user, searches } = setup()
    server.use(
      http.get(api('/finances/currencies'), () => HttpResponse.json(['EUR', 'USD'])),
      http.get(api('/goals'), () => HttpResponse.json([])),
      http.get(api(`/finances/items/${phone.id}`), () => HttpResponse.json(phone)),
    )
    await user.click(await screen.findByRole('button', { name: 'Phone' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit item' })
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    await user.selectOptions(screen.getByLabelText('Kind'), 'income')
    await vi.waitFor(() => expect(searches.at(-1)).toContain('kind=income'))
    expect(screen.queryByRole('region', { name: 'Expenses' })).not.toBeInTheDocument()
  })

  it('says when there are no items yet', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/finances/items'), () => HttpResponse.json([])),
      http.get(api('/finances/categories'), () => HttpResponse.json([])),
      http.get(api('/finances/settings'), () => HttpResponse.json({ base_currency: 'EUR' })),
    )
    renderPage(<ItemsTab />, '/finances')
    expect(await screen.findByText('No incomes or expenses yet')).toBeInTheDocument()
  })
})
