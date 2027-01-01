import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { makeCalendar, makeCalendarGoal, makeGroup, type Calendar, type Group } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { renderRoutes } from '@/test/utils'

import { CalendarPage } from './CalendarPage'

const study = makeGroup({ id: 'study', name: 'Study', color: 'violet' })
const career = makeGroup({ id: 'career', name: 'Career', color: 'sky' })
const course = makeCalendarGoal({ id: 'course', title: 'Course', group_id: 'study', tags: ['ml'] })
const visa = makeCalendarGoal({
  id: 'visa',
  title: 'Visa',
  group_id: 'career',
  tags: ['visa'],
  start_date: '2026-11-03',
  span_start: '2026-11-03',
  span_end: '2026-11-05',
  deadline: '2026-11-05',
})

function setup(
  path = '/calendar?date=2026-11-07',
  data: Calendar = makeCalendar({ goals: [course, visa] }),
  groups: Group[] = [study, career],
) {
  mockSignedIn()
  const requests: string[] = []
  server.use(
    http.get(api('/groups'), () => HttpResponse.json(groups)),
    http.get(api('/calendar'), ({ request }) => {
      requests.push(new URL(request.url).search)
      return HttpResponse.json(data)
    }),
  )
  const view = renderRoutes([{ path: '/calendar', element: <CalendarPage /> }], path)
  return { ...view, requests }
}

const bars = (title: string) => screen.queryAllByRole('button', { name: new RegExp(`^${title},`) })

afterEach(() => {
  vi.useRealTimers()
})

describe('CalendarPage', () => {
  it('shows the month of the date in the URL', async () => {
    const { requests } = setup()
    expect(await screen.findByRole('heading', { name: 'November 2026', level: 2 })).toBeInTheDocument()
    expect((await screen.findAllByRole('button', { name: /^Course,/ })).length).toBeGreaterThan(0)
    expect(requests).toContain('?from=2026-10-26&to=2026-12-06')
  })

  it('pages to the next month', async () => {
    const { user, requests } = setup()
    await screen.findByRole('heading', { name: 'November 2026' })
    await user.click(screen.getByRole('button', { name: 'Next month' }))
    expect(await screen.findByRole('heading', { name: 'December 2026' })).toBeInTheDocument()
    await vi.waitFor(() => expect(requests).toContain('?from=2026-11-30&to=2027-01-03'))
  })

  it('switches views from the keyboard and jumps back to today', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-11-07T10:00:00Z'))
    const { user } = setup('/calendar?date=2027-03-10')
    await screen.findByRole('heading', { name: 'March 2027' })
    await user.keyboard('t')
    expect(await screen.findByRole('heading', { name: 'November 2026' })).toBeInTheDocument()
    await user.keyboard('w')
    expect(await screen.findByRole('heading', { name: 'Nov 2 – 8, 2026' })).toBeInTheDocument()
    await user.keyboard('l')
    expect(await screen.findByRole('heading', { name: 'Oct 2026 – Mar 2027' })).toBeInTheDocument()
  })

  it('hides a topic from its chip', async () => {
    const { user } = setup()
    await screen.findAllByRole('button', { name: /^Course,/ })
    await user.click(screen.getByRole('button', { name: 'Study' }))
    expect(screen.getByRole('button', { name: 'Study' })).toHaveAttribute('aria-pressed', 'false')
    expect(bars('Course')).toHaveLength(0)
    expect(bars('Visa').length).toBeGreaterThan(0)
  })

  it('keeps tag filters in the URL', async () => {
    setup('/calendar?date=2026-11-07&tags=visa')
    await screen.findAllByRole('button', { name: /^Visa,/ })
    expect(screen.getByRole('button', { name: '#visa' })).toHaveAttribute('aria-pressed', 'true')
    expect(bars('Course')).toHaveLength(0)
  })

  it('explains when filters hide everything, and clears them', async () => {
    const { user } = setup('/calendar?date=2026-11-07&kinds=habit')
    expect(await screen.findByText('No goals match these filters')).toBeInTheDocument()
    await user.click(screen.getAllByRole('button', { name: 'Clear filters' })[0])
    expect(bars('Course').length).toBeGreaterThan(0)
  })

  it('points to the goals page when there is nothing yet', async () => {
    setup('/calendar?date=2026-11-07', makeCalendar(), [])
    expect(await screen.findByText('Nothing on the calendar yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to goals' })).toHaveAttribute('href', '/goals')
  })

  it('says when the calendar cannot load', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/groups'), () => HttpResponse.json([study])),
      http.get(api('/calendar'), () => apiError(500, 'internal_error', 'Boom')),
    )
    renderRoutes([{ path: '/calendar', element: <CalendarPage /> }], '/calendar?date=2026-11-07')
    expect(await screen.findByText("Couldn't load the calendar")).toBeInTheDocument()
  })

  it('opens the popover for a goal', async () => {
    const { user } = setup()
    const [first] = await screen.findAllByRole('button', { name: /^Visa,/ })
    await user.click(first)
    expect(screen.getByRole('dialog', { name: 'Visa' })).toBeInTheDocument()
  })

  it('narrows by kind, status and priority under More filters', async () => {
    const done = makeCalendarGoal({ id: 'done', title: 'Done', group_id: 'study', status: 'completed', completed_on: '2026-11-04' })
    const { user } = setup('/calendar?date=2026-11-07', makeCalendar({ goals: [course, visa, done] }))
    await screen.findAllByRole('button', { name: /^Done,/ })
    const more = screen.getByRole('button', { name: 'More filters' })
    await user.click(more)
    expect(more).toHaveAttribute('aria-expanded', 'true')
    await user.click(screen.getByRole('checkbox', { name: 'Completed' }))
    expect(bars('Done')).toHaveLength(0)
    await user.click(screen.getByRole('checkbox', { name: 'Medium' }))
    expect(bars('Course')).toHaveLength(0)
    await user.click(screen.getByRole('checkbox', { name: 'Medium' }))
    await user.click(screen.getByRole('checkbox', { name: 'Target' }))
    expect(bars('Visa')).toHaveLength(0)
    await user.click(screen.getAllByRole('button', { name: 'Clear filters' })[0])
    expect(bars('Done').length).toBeGreaterThan(0)
  })

  it('opens a day from the month and steps back a day', async () => {
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: /^Thursday, November 5, 2026/ }))
    expect(await screen.findByRole('heading', { name: 'Thursday, Nov 5, 2026' })).toBeInTheDocument()
    expect(screen.getByRole('region', { name: 'Due' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Previous day' }))
    expect(await screen.findByRole('heading', { name: 'Wednesday, Nov 4, 2026' })).toBeInTheDocument()
  })

  it('regroups and zooms the timeline', async () => {
    const { user, requests } = setup('/calendar?date=2026-11-07&view=timeline')
    expect(await screen.findByRole('heading', { name: 'Oct 2026 – Mar 2027' })).toBeInTheDocument()
    await user.click(within(screen.getByRole('group', { name: 'Rows' })).getByRole('radio', { name: 'Tag' }))
    expect(await screen.findByRole('heading', { name: '#ml' })).toBeInTheDocument()
    await user.click(within(screen.getByRole('group', { name: 'Zoom' })).getByRole('radio', { name: 'Year' }))
    expect(await screen.findByRole('heading', { name: 'Sep 2026 – Aug 2027' })).toBeInTheDocument()
    await vi.waitFor(() => expect(requests).toContain('?from=2026-09-01&to=2027-08-31'))
  })

  it('ignores shortcuts typed with a modifier', async () => {
    const { user } = setup()
    await screen.findByRole('heading', { name: 'November 2026' })
    await user.keyboard('{Control>}w{/Control}')
    await user.keyboard('{ArrowRight}')
    expect(await screen.findByRole('heading', { name: 'December 2026' })).toBeInTheDocument()
  })
})
