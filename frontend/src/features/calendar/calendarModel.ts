/** Pure calendar helpers: filtering, what happens on which day, lanes, timeline rows, risk. */
import type { Schemas } from '@/api/client'
import { buildForest, flattenForest } from '@/features/goals/hierarchy'

import type { Calendar, CalendarGoal, HabitPeriod } from './api'
import { addDaysISO, daysBetween, mondayOf } from './calendarDates'

type GoalKind = Schemas['GoalKind']
type GoalStatus = Schemas['GoalStatus']

export type CalendarFilters = {
  /** Topics (group ids) to show; null shows all. */
  topics: Set<string> | null
  /** Empty = any; otherwise a goal must carry at least one of these tags. */
  tags: Set<string>
  kinds: Set<GoalKind> | null
  statuses: Set<GoalStatus>
  priorities: Set<number> | null
}

export const DEFAULT_STATUSES: ReadonlySet<GoalStatus> = new Set<GoalStatus>(['active', 'paused', 'blocked', 'completed'])
/** A week with at least this many deadlines is a crunch week. */
export const CRUNCH_DEADLINES = 3
/** `pace_gap` (expected − actual, ≥ 0) at or above this reads as "behind". */
export const BEHIND_THRESHOLD = 0.1

export type DayEvents = {
  deadlines: CalendarGoal[]
  starts: CalendarGoal[]
  completions: CalendarGoal[]
  activity: { goal: CalendarGoal; value: number }[]
}

export type Lane = {
  goal: CalendarGoal
  startCol: number
  endCol: number
  lane: number
  continuesLeft: boolean
  continuesRight: boolean
}

export type RowGrouping = 'topic' | 'tag' | 'none'
export type TimelineSection = { key: string; label: string; rows: { goal: CalendarGoal; depth: number }[] }
export type Risk = 'overdue' | 'behind' | 'on_track' | 'done' | null

export function applyFilters(cal: Calendar, f: CalendarFilters): Calendar {
  const goals = cal.goals.filter(
    (g) =>
      (f.topics === null || f.topics.has(g.group_id)) &&
      (f.tags.size === 0 || g.tags.some((t) => f.tags.has(t))) &&
      (f.kinds === null || f.kinds.has(g.kind)) &&
      f.statuses.has(g.status) &&
      (f.priorities === null || f.priorities.has(g.priority)),
  )
  const kept = new Set(goals.map((g) => g.id))
  const hidden = new Set(cal.goals.filter((g) => !kept.has(g.id)).map((g) => g.id))
  return {
    ...cal,
    goals,
    // Notes follow their goal; unattached notes (and goals not on the calendar) always show.
    artefacts_created: cal.artefacts_created.filter((n) => n.goal_id === null || !hidden.has(n.goal_id)),
    activity: cal.activity.filter((a) => kept.has(a.goal_id)),
    habit_periods: cal.habit_periods.filter((p) => kept.has(p.goal_id)),
  }
}

export const tagsOf = (goals: CalendarGoal[]): string[] => [...new Set(goals.flatMap((g) => g.tags))].sort()

export function eventsByDay(cal: Calendar): Map<string, DayEvents> {
  const out = new Map<string, DayEvents>()
  const day = (date: string) => {
    let events = out.get(date)
    if (!events) {
      events = { deadlines: [], starts: [], completions: [], activity: [] }
      out.set(date, events)
    }
    return events
  }
  const byId = new Map(cal.goals.map((g) => [g.id, g]))
  for (const g of cal.goals) {
    day(g.start_date).starts.push(g)
    if (g.deadline) day(g.deadline).deadlines.push(g)
    if (g.completed_on) day(g.completed_on).completions.push(g)
  }
  for (const a of cal.activity) {
    const goal = byId.get(a.goal_id)
    if (goal) day(a.date).activity.push({ goal, value: a.value })
  }
  return out
}

/** Last day a goal occupies, counting its overdue tail. */
export const spanEnd = (g: CalendarGoal) => (g.overdue_days > 0 ? addDaysISO(g.span_end, g.overdue_days) : g.span_end)

export const spansOn = (cal: Calendar, day: string): CalendarGoal[] =>
  cal.goals.filter((g) => g.span_start <= day && day <= spanEnd(g))

/** Goals clipped to one Monday–Sunday row and packed into lanes, longest first (greedy). */
export function weekLanes(goals: CalendarGoal[], week: string[]): Lane[] {
  const first = week[0]
  const last = week[week.length - 1]
  const visible = goals
    .filter((g) => g.span_start <= last && spanEnd(g) >= first)
    .map((g) => {
      const start = g.span_start < first ? first : g.span_start
      const end = spanEnd(g) > last ? last : spanEnd(g)
      return { goal: g, startCol: daysBetween(first, start), endCol: daysBetween(first, end) }
    })
    .sort((a, b) => b.endCol - b.startCol - (a.endCol - a.startCol) || a.startCol - b.startCol)
  const taken: [number, number][][] = [] // column intervals occupied in each lane
  const fits = (lane: [number, number][], start: number, end: number) => lane.every(([s, e]) => end < s || start > e)
  return visible.map((v) => {
    let lane = taken.findIndex((intervals) => fits(intervals, v.startCol, v.endCol))
    if (lane === -1) lane = taken.push([]) - 1
    taken[lane].push([v.startCol, v.endCol])
    return {
      ...v,
      lane,
      continuesLeft: v.goal.span_start < first,
      continuesRight: spanEnd(v.goal) > last,
    }
  })
}

const treeRows = (goals: CalendarGoal[]) => flattenForest(buildForest(goals))

export function timelineRows(goals: CalendarGoal[], groupNames: Map<string, string>, by: RowGrouping): TimelineSection[] {
  if (by === 'none') return [{ key: 'all', label: 'All goals', rows: treeRows(goals) }]
  if (by === 'topic') {
    const ids = [...new Set(goals.map((g) => g.group_id))]
    const label = (id: string) => groupNames.get(id) ?? 'Other'
    return ids
      .sort((a, b) => label(a).localeCompare(label(b)))
      .map((id) => ({ key: id, label: label(id), rows: treeRows(goals.filter((g) => g.group_id === id)) }))
  }
  const sections: TimelineSection[] = tagsOf(goals).map((tag) => ({
    key: `tag:${tag}`,
    label: `#${tag}`,
    rows: treeRows(goals.filter((g) => g.tags.includes(tag))),
  }))
  const untagged = goals.filter((g) => g.tags.length === 0)
  if (untagged.length > 0) sections.push({ key: 'untagged', label: 'No tag', rows: treeRows(untagged) })
  return sections
}

/** Deadline counts of crunch weeks, keyed by the week's Monday. */
export function crunchWeeks(goals: CalendarGoal[]): Map<string, number> {
  const counts = new Map<string, number>()
  for (const g of goals) {
    if (g.deadline) counts.set(mondayOf(g.deadline), (counts.get(mondayOf(g.deadline)) ?? 0) + 1)
  }
  return new Map([...counts].filter(([, n]) => n >= CRUNCH_DEADLINES).sort(([a], [b]) => a.localeCompare(b)))
}

export function riskOf(g: CalendarGoal): Risk {
  if (g.status === 'completed') return 'done'
  if (g.status !== 'active') return null
  if (g.overdue_days > 0) return 'overdue'
  if ((g.pace_gap ?? 0) >= BEHIND_THRESHOLD) return 'behind'
  return 'on_track'
}

export const periodOn = (cal: Calendar, goalId: string, day: string): HabitPeriod | undefined =>
  cal.habit_periods.find((p) => p.goal_id === goalId && p.start <= day && day <= p.end)
