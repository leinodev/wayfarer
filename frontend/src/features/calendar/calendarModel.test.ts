import { describe, expect, it } from 'vitest'

import { makeCalendar, makeCalendarGoal } from '@/test/fixtures'

import {
  applyFilters,
  crunchWeeks,
  DEFAULT_STATUSES,
  eventsByDay,
  periodOn,
  riskOf,
  spansOn,
  tagsOf,
  timelineRows,
  weekLanes,
  type CalendarFilters,
} from './calendarModel'

const all: CalendarFilters = {
  topics: null,
  tags: new Set(),
  kinds: null,
  statuses: new Set(DEFAULT_STATUSES),
  priorities: null,
}

const course = makeCalendarGoal({ id: 'course', title: 'Course', group_id: 'study', tags: ['ml'], priority: 2 })
const visa = makeCalendarGoal({
  id: 'visa',
  title: 'Visa',
  group_id: 'career',
  kind: 'milestone',
  tags: ['visa', 'ml'],
  span_start: '2026-11-03',
  span_end: '2026-11-05',
  start_date: '2026-11-03',
  deadline: '2026-11-05',
})
const gym = makeCalendarGoal({
  id: 'gym',
  title: 'Gym',
  group_id: 'health',
  kind: 'habit',
  deadline: null,
  span_end: '2026-11-07',
  open_ended: true,
  priority: 4,
})
const dropped = makeCalendarGoal({ id: 'dropped', title: 'Dropped', status: 'cancelled' })
const cal = makeCalendar({
  goals: [course, visa, gym, dropped],
  activity: [
    { date: '2026-11-02', goal_id: 'gym', value: 1 },
    { date: '2026-11-04', goal_id: 'course', value: 3 },
  ],
  habit_periods: [{ goal_id: 'gym', start: '2026-11-02', end: '2026-11-08', target: 3, done: 1, met: false }],
})
const ids = (goals: { id: string }[]) => goals.map((g) => g.id)

describe('applyFilters', () => {
  it('hides cancelled and failed goals by default', () => {
    expect(ids(applyFilters(cal, all).goals)).toEqual(['course', 'visa', 'gym'])
  })

  it('filters by topic and drops the activity and habit periods of hidden goals', () => {
    const out = applyFilters(cal, { ...all, topics: new Set(['study']) })
    expect(ids(out.goals)).toEqual(['course'])
    expect(out.activity.map((a) => a.goal_id)).toEqual(['course'])
    expect(out.habit_periods).toEqual([])
  })

  it('keeps notes written on shown goals and unattached notes', () => {
    const notes = makeCalendar({
      ...cal,
      artefacts_created: [
        { date: '2026-11-07', artefact_id: 'n1', title: 'Course notes', goal_id: 'course' },
        { date: '2026-11-07', artefact_id: 'n2', title: 'Visa notes', goal_id: 'visa' },
        { date: '2026-11-07', artefact_id: 'n3', title: 'Loose', goal_id: null },
      ],
    })
    const out = applyFilters(notes, { ...all, topics: new Set(['study']) })
    expect(out.artefacts_created.map((n) => n.artefact_id)).toEqual(['n1', 'n3'])
  })

  it('keeps goals carrying any of the chosen tags', () => {
    expect(ids(applyFilters(cal, { ...all, tags: new Set(['visa', 'nope']) }).goals)).toEqual(['visa'])
    expect(ids(applyFilters(cal, { ...all, tags: new Set(['ml']) }).goals)).toEqual(['course', 'visa'])
  })

  it('combines kind, status and priority', () => {
    expect(ids(applyFilters(cal, { ...all, kinds: new Set(['habit', 'milestone']) }).goals)).toEqual(['visa', 'gym'])
    expect(ids(applyFilters(cal, { ...all, priorities: new Set([2]) }).goals)).toEqual(['course'])
    expect(ids(applyFilters(cal, { ...all, statuses: new Set(['cancelled']) }).goals)).toEqual(['dropped'])
  })
})

it('lists every tag once, sorted', () => {
  expect(tagsOf(cal.goals)).toEqual(['ml', 'visa'])
})

describe('eventsByDay', () => {
  it('files deadlines, starts, completions and activity under their dates', () => {
    const done = makeCalendarGoal({ id: 'done', status: 'completed', completed_on: '2026-11-04', start_date: '2026-09-01' })
    const days = eventsByDay(
      makeCalendar({ goals: [visa, done], activity: [{ date: '2026-11-04', goal_id: 'visa', value: 2 }] }),
    )
    expect(ids(days.get('2026-11-03')?.starts ?? [])).toEqual(['visa'])
    expect(ids(days.get('2026-11-05')?.deadlines ?? [])).toEqual(['visa'])
    expect(ids(days.get('2026-11-04')?.completions ?? [])).toEqual(['done'])
    expect(days.get('2026-11-04')?.activity.map((a) => [a.goal.id, a.value])).toEqual([['visa', 2]])
  })
})

describe('spansOn', () => {
  it('includes the overdue tail', () => {
    const late = makeCalendarGoal({ id: 'late', span_start: '2026-10-01', span_end: '2026-11-03', overdue_days: 4 })
    const c = makeCalendar({ goals: [late, visa] })
    expect(ids(spansOn(c, '2026-11-07'))).toEqual(['late'])
    expect(ids(spansOn(c, '2026-11-08'))).toEqual([])
    expect(ids(spansOn(c, '2026-11-04'))).toEqual(['late', 'visa'])
  })
})

describe('weekLanes', () => {
  const week = ['2026-11-02', '2026-11-03', '2026-11-04', '2026-11-05', '2026-11-06', '2026-11-07', '2026-11-08']

  it('clips a long span to the week and marks both continuations', () => {
    expect(weekLanes([course], week)).toEqual([
      { goal: course, startCol: 0, endCol: 6, lane: 0, continuesLeft: true, continuesRight: true },
    ])
  })

  it('stacks overlapping spans and reuses free lanes, longest first', () => {
    const early = makeCalendarGoal({ id: 'early', span_start: '2026-11-02', span_end: '2026-11-02' })
    const lanes = weekLanes([visa, early, course], week)
    expect(lanes.map((l) => [l.goal.id, l.lane, l.startCol, l.endCol])).toEqual([
      ['course', 0, 0, 6],
      ['visa', 1, 1, 3],
      ['early', 1, 0, 0],
    ])
    expect(lanes.find((l) => l.goal.id === 'visa')).toMatchObject({ continuesLeft: false, continuesRight: false })
  })

  it('leaves out spans outside the week', () => {
    const later = makeCalendarGoal({ span_start: '2026-11-09', span_end: '2026-11-20' })
    expect(weekLanes([later], week)).toEqual([])
  })
})

describe('timelineRows', () => {
  const names = new Map([
    ['study', 'Study'],
    ['career', 'Career'],
  ])
  const portfolio = makeCalendarGoal({ id: 'portfolio', title: 'Portfolio', group_id: 'study', parent_goal_id: 'course' })

  it('groups by topic in name order, subtasks indented under their parent', () => {
    const sections = timelineRows([portfolio, visa, course], names, 'topic')
    expect(sections.map((s) => s.label)).toEqual(['Career', 'Study'])
    expect(sections[1].rows.map((r) => [r.goal.id, r.depth])).toEqual([
      ['course', 0],
      ['portfolio', 1],
    ])
  })

  it('makes a subtask a root when its parent is filtered out', () => {
    expect(timelineRows([portfolio], names, 'topic')[0].rows).toEqual([{ goal: portfolio, depth: 0 }])
  })

  it('puts a goal under each of its tags, and untagged goals last', () => {
    const sections = timelineRows([course, visa, gym], names, 'tag')
    expect(sections.map((s) => [s.label, ids(s.rows.map((r) => r.goal))])).toEqual([
      ['#ml', ['course', 'visa']],
      ['#visa', ['visa']],
      ['No tag', ['gym']],
    ])
  })

  it('keeps one section without grouping', () => {
    expect(timelineRows([course, visa], names, 'none').map((s) => s.label)).toEqual(['All goals'])
  })
})

describe('crunchWeeks', () => {
  const due = (deadline: string) => makeCalendarGoal({ deadline })

  it('flags Monday-keyed weeks with at least three deadlines', () => {
    const weeks = crunchWeeks([
      due('2026-11-02'),
      due('2026-11-04'),
      due('2026-11-08'),
      due('2026-11-09'),
      due('2026-11-10'),
    ])
    expect([...weeks]).toEqual([['2026-11-02', 3]])
  })
})

describe('riskOf', () => {
  it('reads completion, lateness and pace', () => {
    expect(riskOf(makeCalendarGoal({ status: 'completed', overdue_days: 0 }))).toBe('done')
    expect(riskOf(makeCalendarGoal({ overdue_days: 2 }))).toBe('overdue')
    expect(riskOf(makeCalendarGoal({ pace_gap: 0.1 }))).toBe('behind')
    expect(riskOf(makeCalendarGoal({ pace_gap: 0.099 }))).toBe('on_track')
    expect(riskOf(makeCalendarGoal({ status: 'paused', pace_gap: 0.5 }))).toBeNull()
  })
})

it('finds the habit period containing a day', () => {
  expect(periodOn(cal, 'gym', '2026-11-05')?.done).toBe(1)
  expect(periodOn(cal, 'gym', '2026-11-09')).toBeUndefined()
})
