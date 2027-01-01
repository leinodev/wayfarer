import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import type { CalendarExtra } from '@/modules/types'
import { makeCalendar, makeCalendarGoal, makeGoalDetail, type Calendar } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { DayView } from './DayView'
import { GoalPopover } from './GoalPopover'
import { MonthView } from './MonthView'
import { TimelineView } from './TimelineView'
import type { ViewProps } from './viewProps'
import { WeekView } from './WeekView'
import { YearView } from './YearView'

const topics = new Map([
  ['study', { name: 'Study', color: 'violet' as const }],
  ['career', { name: 'Career', color: 'sky' as const }],
])

function props(cal: Calendar, over: Partial<ViewProps> = {}): ViewProps {
  return {
    cal,
    date: '2026-11-07',
    today: '2026-11-07',
    zoom: 'quarter',
    by: 'topic',
    topics,
    onOpenGoal: vi.fn(),
    onOpenDay: vi.fn(),
    onOpenMonth: vi.fn(),
    ...over,
  }
}

const course = makeCalendarGoal({ id: 'course', title: 'Course', group_id: 'study' }) // Oct 1 – Dec 15

describe('MonthView', () => {
  it('draws a long goal once per week row, marking where it continues', () => {
    renderPage(<MonthView {...props(makeCalendar({ goals: [course] }))} />)
    const bars = screen.getAllByRole('button', { name: /^Course, Oct 1 – Dec 15/ })
    expect(bars).toHaveLength(6)
    expect(bars[0]).toHaveAttribute('data-continues', 'both')
  })

  it('shows three lanes and counts the rest per day', async () => {
    const many = ['A', 'B', 'C', 'D', 'E'].map((t) =>
      makeCalendarGoal({ title: t, group_id: 'study', span_start: '2026-11-04', span_end: '2026-11-04' }),
    )
    const p = props(makeCalendar({ goals: many }))
    const { user } = renderPage(<MonthView {...p} />)
    expect(screen.getAllByRole('button', { name: /^[A-E], Nov 4/ })).toHaveLength(3)
    await user.click(screen.getByRole('button', { name: '2 more on Wednesday, November 4' }))
    expect(p.onOpenDay).toHaveBeenCalledWith('2026-11-04')
  })

  it('marks today and names each day with what happens on it', () => {
    const visa = makeCalendarGoal({
      title: 'Visa',
      group_id: 'career',
      start_date: '2026-11-03',
      span_start: '2026-11-03',
      deadline: '2026-11-05',
      span_end: '2026-11-05',
    })
    const cal = makeCalendar({ goals: [visa], activity: [{ date: '2026-11-05', goal_id: visa.id, value: 1 }] })
    renderPage(<MonthView {...props(cal)} />)
    expect(screen.getByRole('button', { name: /^Saturday, November 7, 2026/ })).toHaveAttribute('aria-current', 'date')
    expect(
      screen.getByRole('button', { name: 'Thursday, November 5, 2026: 1 deadline, 1 goal logged' }),
    ).toBeInTheDocument()
  })

  it('flags crunch weeks for screen readers', () => {
    const due = (title: string, d: string) => makeCalendarGoal({ title, deadline: d, span_start: d, span_end: d })
    const goals = [due('a', '2026-11-02'), due('b', '2026-11-03'), due('c', '2026-11-04')]
    renderPage(<MonthView {...props(makeCalendar({ goals }))} />)
    expect(screen.getByText('Crunch week: 3 deadlines')).toBeInTheDocument()
  })

  it('opens a goal from its bar', async () => {
    const p = props(makeCalendar({ goals: [course] }))
    const { user } = renderPage(<MonthView {...p} />)
    await user.click(screen.getAllByRole('button', { name: /^Course,/ })[0])
    expect(p.onOpenGoal).toHaveBeenCalledWith(course)
  })
})

describe('TimelineView', () => {
  const portfolio = makeCalendarGoal({
    id: 'portfolio',
    title: 'Portfolio',
    group_id: 'study',
    parent_goal_id: 'course',
    tags: ['ml'],
    span_start: '2026-10-12',
    span_end: '2026-11-03',
    overdue_days: 4,
    progress: 0.35,
  })
  const apply = makeCalendarGoal({
    title: 'Apply',
    group_id: 'career',
    deadline: null,
    span_end: '2026-11-07',
    open_ended: true,
  })
  const cal = makeCalendar({ range_from: '2026-10-01', range_to: '2027-03-31', goals: [course, portfolio, apply] })

  it('groups rows by topic and indents subtasks under their parent', () => {
    renderPage(<TimelineView {...props(cal)} />)
    const sections = screen.getAllByRole('region')
    expect(sections.map((s) => within(s).getByRole('heading').textContent)).toEqual(['Career', 'Study'])
    const rows = within(sections[1]).getAllByRole('listitem')
    expect(rows.map((r) => [r.dataset.depth, within(r).getByRole('link').textContent])).toEqual([
      ['0', 'Course'],
      ['1', 'Portfolio'],
    ])
  })

  it('says when a goal is overdue or open-ended', () => {
    renderPage(<TimelineView {...props(cal)} />)
    expect(screen.getByText('Overdue 4d')).toBeInTheDocument()
    expect(
      screen.getByRole('button', { name: /^Portfolio, Oct 12 – Nov 3, overdue by 4 days, 35% done/ }),
    ).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /^Apply, Oct 1 – Nov 7 \(open-ended\)/ })).toBeInTheDocument()
  })

  it('can group by tag instead', () => {
    renderPage(<TimelineView {...props(cal, { by: 'tag' })} />)
    expect(screen.getAllByRole('region').map((s) => within(s).getByRole('heading').textContent)).toEqual([
      '#ml',
      'No tag',
    ])
  })
})

describe('DayView', () => {
  const gym = makeCalendarGoal({
    id: 'gym',
    title: 'Gym',
    kind: 'habit',
    group_id: 'study',
    deadline: null,
    span_end: '2026-11-07',
    open_ended: true,
  })
  const due = makeCalendarGoal({
    title: 'Visa',
    group_id: 'career',
    deadline: '2026-11-07',
    span_start: '2026-11-01',
    span_end: '2026-11-07',
  })
  const late = makeCalendarGoal({
    title: 'Late',
    group_id: 'study',
    deadline: '2026-11-03',
    span_end: '2026-11-03',
    overdue_days: 4,
  })
  const cal = makeCalendar({
    goals: [course, gym, due, late],
    activity: [{ date: '2026-11-07', goal_id: 'course', value: 2 }],
    habit_periods: [{ goal_id: 'gym', start: '2026-11-02', end: '2026-11-08', target: 3, done: 1, met: false }],
  })

  it('lists what is overdue, due, in progress and logged that day', () => {
    renderPage(<DayView {...props(cal)} />)
    const section = (name: string) => screen.getByRole('region', { name })
    expect(within(section('Overdue')).getByRole('button', { name: /^Late/ })).toBeInTheDocument()
    expect(within(section('Due')).getByRole('button', { name: /^Visa/ })).toBeInTheDocument()
    expect(within(section('Habits this period')).getByText('1 / 3')).toBeInTheDocument()
    expect(within(section('Logged')).getByText(/\+2 h/)).toBeInTheDocument()
    expect(within(section('In progress')).getByRole('button', { name: /^Course/ })).toBeInTheDocument()
    expect(within(section('Check-in')).getByRole('link', { name: "Do today's check-in" })).toHaveAttribute(
      'href',
      '/checkin',
    )
  })

  it('offers logging a habit today', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/goals'), () => HttpResponse.json([])),
      http.get(api('/groups'), () => HttpResponse.json([])),
    )
    const { user } = renderPage(<DayView {...props(cal)} />)
    await user.click(screen.getByRole('button', { name: 'Log Gym' }))
    expect(screen.getByRole('dialog', { name: 'Log progress' })).toBeInTheDocument()
  })

  it('links the notes written that day', () => {
    const day = makeCalendar({
      ...cal,
      artefacts_created: [
        { date: '2026-11-07', artefact_id: 'n1', title: 'Retro notes', goal_id: 'course' },
        { date: '2026-11-06', artefact_id: 'n2', title: 'Yesterday', goal_id: null },
      ],
    })
    renderPage(<DayView {...props(day)} />)
    const notes = screen.getByRole('region', { name: 'Notes written' })
    expect(within(notes).getByRole('link', { name: 'Retro notes' })).toHaveAttribute('href', '/artefacts/n1')
    expect(within(notes).queryByText('Yesterday')).not.toBeInTheDocument()
  })

  it('reassures on an empty day', () => {
    renderPage(<DayView {...props(makeCalendar(), { date: '2026-11-20' })} />)
    expect(screen.getByText('Nothing scheduled. A good day to get ahead.')).toBeInTheDocument()
  })
})

describe('WeekView', () => {
  it('shows each day with its deadlines and opens the day', async () => {
    const visa = makeCalendarGoal({
      title: 'Visa',
      deadline: '2026-11-05',
      span_start: '2026-11-03',
      span_end: '2026-11-05',
    })
    const p = props(makeCalendar({ goals: [visa] }))
    const { user } = renderPage(<WeekView {...p} />)
    const thursday = screen.getByRole('region', { name: 'Thursday, Nov 5' })
    expect(within(thursday).getByRole('button', { name: 'Deadline: Visa' })).toBeInTheDocument()
    await user.click(within(thursday).getByRole('button', { name: 'Open Thursday, Nov 5' }))
    expect(p.onOpenDay).toHaveBeenCalledWith('2026-11-05')
  })
})

describe('WeekView habits', () => {
  it('shows each habit with its count for the week', async () => {
    const gym = makeCalendarGoal({ id: 'gym', title: 'Gym', kind: 'habit', deadline: null, open_ended: true })
    const cal = makeCalendar({
      goals: [gym],
      habit_periods: [{ goal_id: 'gym', start: '2026-11-02', end: '2026-11-08', target: 3, done: 3, met: true }],
      checkin_dates: ['2026-11-03'],
    })
    const p = props(cal)
    const { user } = renderPage(<WeekView {...p} />)
    await user.click(screen.getByRole('button', { name: /Gym 3\/3/ }))
    expect(p.onOpenGoal).toHaveBeenCalledWith(gym)
    expect(within(screen.getByRole('region', { name: 'Tuesday, Nov 3' })).getByText(/checked in/)).toBeInTheDocument()
  })
})

describe('YearView', () => {
  it('summarises deadlines per month and opens a month', async () => {
    const visa = makeCalendarGoal({ title: 'Visa', deadline: '2026-11-05' })
    const p = props(makeCalendar({ range_from: '2026-01-01', range_to: '2026-12-31', goals: [visa, course] }))
    const { user } = renderPage(<YearView {...p} />)
    await user.click(screen.getByRole('button', { name: 'November: 1 deadline' }))
    expect(p.onOpenMonth).toHaveBeenCalledWith('2026-11-01')
    expect(screen.getByRole('button', { name: 'December: 1 deadline' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'January: no deadlines' })).toBeInTheDocument()
  })

  it('opens a day from the heatmap', async () => {
    const p = props(makeCalendar({ activity: [{ date: '2026-03-02', goal_id: 'x', value: 1 }] }))
    const { user } = renderPage(<YearView {...p} />)
    await user.click(screen.getByRole('button', { name: 'Mar 2: 1 goal moved' }))
    expect(p.onOpenDay).toHaveBeenCalledWith('2026-03-02')
  })
})

describe('GoalPopover', () => {
  it('reschedules a goal', async () => {
    mockSignedIn()
    let body: unknown
    server.use(
      http.patch(api('/goals/course'), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(makeGoalDetail({ id: 'course' }))
      }),
    )
    const onClose = vi.fn()
    const { user } = renderPage(
      <GoalPopover goal={course} topic={topics.get('study')} today="2026-11-07" onClose={onClose} />,
    )
    expect(screen.getByRole('link', { name: 'Open goal' })).toHaveAttribute('href', '/goals/course')
    const deadline = screen.getByLabelText('Deadline')
    await user.clear(deadline)
    await user.type(deadline, '2026-12-20')
    await user.click(screen.getByRole('button', { name: 'Save dates' }))
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(body).toEqual({ start_date: '2026-10-01', deadline: '2026-12-20' })
  })

  it('refuses a deadline before the start', async () => {
    const { user } = renderPage(<GoalPopover goal={course} topic={undefined} today="2026-11-07" onClose={vi.fn()} />)
    const deadline = screen.getByLabelText('Deadline')
    await user.clear(deadline)
    await user.type(deadline, '2026-09-01')
    await user.click(screen.getByRole('button', { name: 'Save dates' }))
    expect(screen.getByText('Deadline must be on or after the start')).toBeInTheDocument()
  })

  it('shows server validation on the field', async () => {
    mockSignedIn()
    server.use(
      http.patch(api('/goals/course'), () =>
        apiError(422, 'validation_error', 'Invalid goal', [
          { loc: ['body', 'deadline'], msg: 'Too far away', type: 'value_error' },
        ]),
      ),
    )
    const { user } = renderPage(<GoalPopover goal={course} topic={undefined} today="2026-11-07" onClose={vi.fn()} />)
    await user.click(screen.getByRole('button', { name: 'Save dates' }))
    expect(await screen.findByText('Too far away')).toBeInTheDocument()
  })
})

describe('module extras', () => {
  const money = (extras: CalendarExtra[]) => [{ id: 'fake', label: 'Money', extras }]
  const rent: CalendarExtra = {
    id: 'rent',
    date: '2026-11-05',
    label: 'Rent',
    detail: '€900.00',
    tone: 'expense',
    status: 'overdue',
    href: '/finances/items/rent',
  }
  const salary: CalendarExtra = { id: 'salary', date: '2026-11-05', label: 'Salary', tone: 'income', status: 'paid' }
  const gym: CalendarExtra = { id: 'gym', date: '2026-11-05', label: 'Gym', tone: 'expense', status: 'upcoming' }

  it('shows two per day in the month and counts the rest', async () => {
    const p = props(makeCalendar(), { extras: money([rent, salary, gym]) })
    const { user } = renderPage(<MonthView {...p} />)
    expect(screen.getByText('Rent')).toHaveClass('text-red-300')
    expect(screen.getByText('Salary')).toHaveClass('line-through')
    expect(screen.queryByText('Gym')).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '1 more Money on Thursday, November 5' }))
    expect(p.onOpenDay).toHaveBeenCalledWith('2026-11-05')
  })

  it('lists them under each day of the week', () => {
    renderPage(<WeekView {...props(makeCalendar(), { extras: money([rent, gym]) })} />)
    const day = screen.getByRole('region', { name: 'Thursday, Nov 5' })
    expect(within(day).getByText('Rent')).toBeInTheDocument()
    expect(within(day).getByText('Gym')).toBeInTheDocument()
  })

  it('gives the day its own section with status and link', () => {
    renderPage(<DayView {...props(makeCalendar(), { date: '2026-11-05', extras: money([rent, salary]) })} />)
    const section = screen.getByRole('region', { name: 'Money' })
    expect(within(section).getByRole('link', { name: 'Rent' })).toHaveAttribute('href', '/finances/items/rent')
    expect(within(section).getByText('€900.00')).toBeInTheDocument()
    expect(within(section).getByText('Overdue')).toBeInTheDocument()
    expect(within(section).getByText('Paid')).toBeInTheDocument()
  })

  it('adds nothing without extras', () => {
    renderPage(<DayView {...props(makeCalendar(), { date: '2026-11-05' })} />)
    expect(screen.queryByRole('region', { name: 'Money' })).not.toBeInTheDocument()
  })
})
