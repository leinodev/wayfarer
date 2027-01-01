import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { FIXED_NOW, makeCheckin } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { CheckinPage } from './CheckinPage'

function setup() {
  mockSignedIn()
  const ranges: string[] = []
  server.use(
    http.get(api('/checkins'), ({ request }) => {
      const p = new URL(request.url).searchParams
      ranges.push(`${p.get('from')}..${p.get('to')}`)
      return HttpResponse.json([
        makeCheckin({ checkin_date: '2026-10-03', productivity: 2 }),
        makeCheckin({ checkin_date: '2026-10-12', productivity: 5, mood: 4 }),
      ])
    }),
    http.get(api('/checkins/:day'), ({ params }) =>
      params.day === '2026-10-12'
        ? HttpResponse.json(makeCheckin({ checkin_date: '2026-10-12', productivity: 5, mood: 4 }))
        : apiError(404, 'not_found', 'No check-in for that day'),
    ),
  )
  return { ...renderPage(<CheckinPage />, '/checkin'), ranges }
}

describe('CheckinPage', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(FIXED_NOW)
  })
  afterEach(() => vi.useRealTimers())

  it('shows the month with each day labelled by its check-in', async () => {
    const { ranges } = setup()
    expect(await screen.findByRole('button', { name: 'October 12, productivity 5 of 5' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'October 3, productivity 2 of 5' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'October 5, no check-in' })).toBeInTheDocument()
    expect(ranges).toEqual(['2026-10-01..2026-10-14'])
  })

  it('opens today by default and does not allow future days', async () => {
    setup()
    expect(await screen.findByRole('heading', { name: 'Wednesday, October 14' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'October 20, no check-in' })).toBeDisabled()
    expect(screen.getByRole('button', { name: 'Next month' })).toBeDisabled()
  })

  it('edits a past day', async () => {
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: 'October 12, productivity 5 of 5' }))
    expect(screen.getByRole('heading', { name: 'Monday, October 12' })).toBeInTheDocument()
    expect(await screen.findByRole('radio', { name: '4', checked: true })).toBeInTheDocument()
  })

  it("puts today's form before the calendar, with large chips", async () => {
    setup()
    const heading = await screen.findByRole('heading', { name: 'Wednesday, October 14' })
    const calendar = screen.getByRole('button', { name: 'Previous month' })
    // DOM order is reading order on a phone: the form comes first.
    expect(heading.compareDocumentPosition(calendar) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    const mood = await screen.findByRole('group', { name: 'Mood' })
    expect(within(mood).getByText('3').className).toContain('size-11')
  })

  it('pages to the previous month', async () => {
    const { user, ranges } = setup()
    await user.click(await screen.findByRole('button', { name: 'Previous month' }))
    expect(await screen.findByText('September 2026')).toBeInTheDocument()
    expect(ranges.at(-1)).toBe('2026-09-01..2026-09-30')
  })
})
