import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { FIXED_NOW, makeEntry, makeGoalDetail, type Entry } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { EntryHistory } from './EntryHistory'

const goal = makeGoalDetail({ title: 'Apply', unit: 'applications', start_date: '2026-01-01' })
const base = `/goals/${goal.id}/entries`

function setup(entries: Entry[] = []) {
  mockSignedIn()
  const ranges: string[] = []
  server.use(
    http.get(api(base), ({ request }) => {
      const params = new URL(request.url).searchParams
      ranges.push(`${params.get('from')}..${params.get('to')}`)
      return HttpResponse.json(entries)
    }),
    http.get(api(`/goals/${goal.id}`), () => HttpResponse.json(goal)),
  )
  return { ...renderPage(<EntryHistory goal={goal} />), ranges }
}

const writeOk = (value: number, note: string | null) =>
  HttpResponse.json({
    entry_date: '2026-10-12', value, note,
    progress: 0.2, progress_label: '6 / 30 applications', target_reached: false,
  })

describe('EntryHistory', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(FIXED_NOW)
  })
  afterEach(() => vi.useRealTimers())

  it("lists this month's entries", async () => {
    const { ranges } = setup([
      makeEntry({ entry_date: '2026-10-12', value: 3, note: 'LinkedIn' }),
      makeEntry({ entry_date: '2026-10-02', value: 1.5 }),
    ])
    expect(await screen.findByText('October 2026')).toBeInTheDocument()
    const row = await screen.findByRole('row', { name: /Oct 12/ })
    expect(row).toHaveTextContent('3 applications')
    expect(row).toHaveTextContent('LinkedIn')
    expect(screen.getByRole('row', { name: /Oct 2/ })).toHaveTextContent('1.5 applications')
    expect(ranges).toEqual(['2026-10-01..2026-10-14'])
    expect(screen.getByRole('button', { name: 'Next month' })).toBeDisabled()
  })

  it('pages back through months', async () => {
    const { user, ranges } = setup()
    await user.click(await screen.findByRole('button', { name: 'Previous month' }))
    expect(await screen.findByText('September 2026')).toBeInTheDocument()
    expect(ranges.at(-1)).toBe('2026-09-01..2026-09-30')
    expect(screen.getByText('Nothing logged in September.')).toBeInTheDocument()
  })

  it('edits an entry in place', async () => {
    let body: unknown
    const entries = [makeEntry({ entry_date: '2026-10-12', value: 3, note: 'LinkedIn' })]
    server.use(
      http.put(api(`${base}/2026-10-12`), async ({ request }) => {
        body = await request.json()
        entries[0] = makeEntry({ entry_date: '2026-10-12', value: 6, note: 'LinkedIn + Indeed' })
        return writeOk(6, 'LinkedIn + Indeed')
      }),
    )
    const { user } = setup(entries)
    await user.click(await screen.findByRole('button', { name: 'Edit Oct 12' }))
    const row = screen.getByRole('row', { name: /Oct 12/ })
    await user.clear(within(row).getByLabelText('Value'))
    await user.type(within(row).getByLabelText('Value'), '6')
    await user.clear(within(row).getByLabelText('Note'))
    await user.type(within(row).getByLabelText('Note'), 'LinkedIn + Indeed')
    await user.click(within(row).getByRole('button', { name: 'Save' }))
    expect(body).toEqual({ value: 6, note: 'LinkedIn + Indeed' })
    expect(await screen.findByText('6 applications')).toBeInTheDocument()
  })

  it('rolls back an edit the server rejects', async () => {
    server.use(http.put(api(`${base}/2026-10-12`), () => apiError(500, 'internal_error', 'Internal server error')))
    const { user } = setup([makeEntry({ entry_date: '2026-10-12', value: 3 })])
    await user.click(await screen.findByRole('button', { name: 'Edit Oct 12' }))
    const row = screen.getByRole('row', { name: /Oct 12/ })
    await user.clear(within(row).getByLabelText('Value'))
    await user.type(within(row).getByLabelText('Value'), '9')
    await user.click(within(row).getByRole('button', { name: 'Save' }))
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't save")
    expect(screen.getByRole('row', { name: /Oct 12/ })).toHaveTextContent('3 applications')
  })

  it('deletes an entry', async () => {
    let deleted = false
    server.use(
      http.delete(api(`${base}/2026-10-12`), () => {
        deleted = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user } = setup([makeEntry({ entry_date: '2026-10-12', value: 3 })])
    await user.click(await screen.findByRole('button', { name: 'Delete Oct 12' }))
    await vi.waitFor(() => expect(deleted).toBe(true))
  })

  it('backfills a past day', async () => {
    let call: { url: string; body: unknown } | undefined
    server.use(
      http.put(api(`${base}/:day`), async ({ request }) => {
        call = { url: request.url, body: await request.json() }
        return writeOk(2, null)
      }),
    )
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: 'Add entry' }))
    const form = screen.getByRole('form', { name: 'Add entry' })
    const day = within(form).getByLabelText('Day')
    expect(day).toHaveAttribute('max', '2026-10-14')
    await user.clear(day)
    await user.type(day, '2026-10-09')
    await user.type(within(form).getByLabelText('Value'), '2')
    await user.click(within(form).getByRole('button', { name: 'Save entry' }))
    await vi.waitFor(() => expect(call?.url).toContain('/entries/2026-10-09'))
    expect(call?.body).toEqual({ value: 2, note: null })
  })
})
