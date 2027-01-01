import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { CategoriesTab } from './CategoriesTab'
import { makeFinCategory, makeFinField } from './testing'

const plan = makeFinField({ label: 'Plan', type: 'select', options: ['Basic', 'Pro'] })
const subs = makeFinCategory({ name: 'Subscriptions', item_count: 2, fields: [plan] })

function setup() {
  mockSignedIn()
  const sent: { method: string; url: string; body: unknown }[] = []
  const record = async ({ request }: { request: Request }) => {
    sent.push({ method: request.method, url: new URL(request.url).pathname, body: await request.json().catch(() => null) })
  }
  server.use(
    http.get(api('/finances/categories'), () => HttpResponse.json([subs])),
    http.post(api('/finances/categories'), async (info) => {
      await record(info)
      return HttpResponse.json(makeFinCategory({ name: 'Car' }), { status: 201 })
    }),
    http.post(api(`/finances/categories/${subs.id}/fields`), async (info) => {
      await record(info)
      return HttpResponse.json(makeFinField(), { status: 201 })
    }),
    http.delete(api(`/finances/categories/${subs.id}/fields/${plan.id}`), async (info) => {
      await record(info)
      return new HttpResponse(null, { status: 204 })
    }),
  )
  return { ...renderPage(<CategoriesTab />), sent }
}

describe('CategoriesTab', () => {
  it('lists categories with their fields and item counts', async () => {
    setup()
    const row = await screen.findByRole('listitem', { name: 'Subscriptions' })
    expect(within(row).getByText('2 items')).toBeInTheDocument()
    expect(within(row).getByText('Plan')).toBeInTheDocument()
  })

  it('creates a category with defaults', async () => {
    const { user, sent } = setup()
    await user.click(await screen.findByRole('button', { name: 'New category' }))
    await user.type(screen.getByLabelText('Name'), 'Car')
    await user.selectOptions(screen.getByLabelText('Applies to'), 'expense')
    await user.selectOptions(screen.getByLabelText('Default frequency'), 'annual')
    await user.click(screen.getByRole('button', { name: 'Create category' }))
    await vi.waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0].body).toMatchObject({ name: 'Car', applies_to: 'expense', default_frequency: 'annual' })
  })

  it('adds a choice field with options and deletes a field after confirming', async () => {
    const { user, sent } = setup()
    await user.click(await screen.findByRole('button', { name: 'Edit Subscriptions' }))
    const fields = screen.getByRole('region', { name: 'Fields' })
    await user.type(within(fields).getByLabelText('New field'), 'Provider')
    await user.selectOptions(within(fields).getByLabelText('Type'), 'select')
    await user.type(within(fields).getByLabelText('Options'), 'Vodafone, Telekom')
    await user.click(within(fields).getByRole('checkbox', { name: 'Required' }))
    await user.click(within(fields).getByRole('button', { name: 'Add field' }))
    await vi.waitFor(() => expect(sent).toHaveLength(1))
    expect(sent[0].body).toEqual({ label: 'Provider', type: 'select', options: ['Vodafone', 'Telekom'], required: true })
    await user.click(within(fields).getByRole('button', { name: 'Delete Plan' }))
    await user.click(screen.getByRole('button', { name: 'Delete' }))
    await vi.waitFor(() => expect(sent.map((s) => s.method)).toContain('DELETE'))
  })
})

describe('CategoriesTab more', () => {
  it('shows an empty state and deletes a category after confirming', async () => {
    mockSignedIn()
    let gone = false
    server.use(
      http.get(api('/finances/categories'), () => HttpResponse.json(gone ? [] : [subs])),
      http.delete(api(`/finances/categories/${subs.id}`), () => {
        gone = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user } = renderPage(<CategoriesTab />)
    await user.click(await screen.findByRole('button', { name: 'Delete category Subscriptions' }))
    await user.click(within(screen.getByRole('dialog')).getByRole('button', { name: 'Delete' }))
    expect(await screen.findByText('No categories yet')).toBeInTheDocument()
  })

  it('edits a category, rejects bad reminder days and reorders fields', async () => {
    mockSignedIn()
    const second = makeFinField({ label: 'Seats', sort_order: 1 })
    const cat = makeFinCategory({ name: 'Software', fields: [plan, second] })
    const sent: { method: string; url: string; body: unknown }[] = []
    const record = async ({ request }: { request: Request }) => {
      sent.push({ method: request.method, url: new URL(request.url).pathname, body: await request.json().catch(() => null) })
    }
    server.use(
      http.get(api('/finances/categories'), () => HttpResponse.json([cat])),
      http.patch(api(`/finances/categories/${cat.id}`), async (info) => {
        await record(info)
        return HttpResponse.json(cat)
      }),
      http.patch(api(`/finances/categories/${cat.id}/fields/:fieldId`), async (info) => {
        await record(info)
        return HttpResponse.json(plan)
      }),
    )
    const { user } = renderPage(<CategoriesTab />)
    await user.click(await screen.findByRole('button', { name: 'Edit Software' }))
    const dialog = screen.getByRole('dialog', { name: 'Edit category' })
    await user.type(within(dialog).getByLabelText('Default reminder days'), '5, 99')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    expect(within(dialog).getByText('Up to 5 whole numbers from 0 to 60, separated by commas')).toBeInTheDocument()
    await user.clear(within(dialog).getByLabelText('Default reminder days'))
    await user.type(within(dialog).getByLabelText('Default reminder days'), '10, 3')
    await user.selectOptions(within(dialog).getByLabelText('Default frequency'), 'monthly')
    await user.click(within(dialog).getByRole('button', { name: 'Save' }))
    await user.click(within(dialog).getByRole('button', { name: 'Move Plan down' }))
    await vi.waitFor(() => expect(sent).toHaveLength(3))
    expect(sent[0]).toMatchObject({ method: 'PATCH', body: { default_frequency: 'monthly', default_reminder_days: [10, 3] } })
    expect(sent.slice(1).map((s) => s.body)).toEqual([{ sort_order: 1 }, { sort_order: 0 }])
  })
})
