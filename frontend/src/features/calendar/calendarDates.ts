/** Date maths for the calendar views. Pure; every value is an ISO `yyyy-MM-dd` string. */
import {
  addDays,
  addMonths,
  addYears,
  eachDayOfInterval,
  endOfMonth,
  endOfWeek,
  endOfYear,
  format,
  startOfMonth,
  startOfWeek,
  startOfYear,
} from 'date-fns'

import { parseISODate, toISODate } from '@/lib/dates'

export type CalendarView = 'month' | 'week' | 'day' | 'timeline' | 'year'
export type TimelineZoom = 'month' | 'quarter' | 'year'

export const CALENDAR_VIEWS: CalendarView[] = ['month', 'week', 'day', 'timeline', 'year']
export const TIMELINE_ZOOMS: TimelineZoom[] = ['month', 'quarter', 'year']

/** ISO weeks: Monday first, matching the API's weekly habit periods. */
const WEEK = { weekStartsOn: 1 } as const

/** Months shown before and after the anchor month, and how far one step moves. */
const TIMELINE: Record<TimelineZoom, { before: number; after: number; step: number }> = {
  month: { before: 1, after: 1, step: 1 },
  quarter: { before: 1, after: 4, step: 3 },
  year: { before: 2, after: 9, step: 6 },
}

/** Inclusive range the view needs from the API. Day views fetch their week (for habit periods). */
export function visibleRange(view: CalendarView, date: string, zoom: TimelineZoom): { from: string; to: string } {
  const d = parseISODate(date)
  const range = (from: Date, to: Date) => ({ from: toISODate(from), to: toISODate(to) })
  switch (view) {
    case 'month':
      return range(startOfWeek(startOfMonth(d), WEEK), endOfWeek(endOfMonth(d), WEEK))
    case 'week':
    case 'day':
      return range(startOfWeek(d, WEEK), endOfWeek(d, WEEK))
    case 'timeline': {
      const t = TIMELINE[zoom]
      return range(startOfMonth(addMonths(d, -t.before)), endOfMonth(addMonths(d, t.after)))
    }
    case 'year':
      return range(startOfYear(d), endOfYear(d))
  }
}

export function step(view: CalendarView, date: string, zoom: TimelineZoom, dir: 1 | -1): string {
  const d = parseISODate(date)
  switch (view) {
    case 'month':
      return toISODate(addMonths(d, dir))
    case 'week':
      return toISODate(addDays(d, 7 * dir))
    case 'day':
      return toISODate(addDays(d, dir))
    case 'timeline':
      return toISODate(addMonths(d, TIMELINE[zoom].step * dir))
    case 'year':
      return toISODate(addYears(d, dir))
  }
}

export function viewTitle(view: CalendarView, date: string, zoom: TimelineZoom): string {
  const d = parseISODate(date)
  switch (view) {
    case 'month':
      return format(d, 'MMMM yyyy')
    case 'week': {
      const start = startOfWeek(d, WEEK)
      const end = endOfWeek(d, WEEK)
      if (start.getFullYear() !== end.getFullYear()) return `${format(start, 'MMM d, yyyy')} – ${format(end, 'MMM d, yyyy')}`
      if (start.getMonth() !== end.getMonth()) return `${format(start, 'MMM d')} – ${format(end, 'MMM d, yyyy')}`
      return `${format(start, 'MMM d')} – ${format(end, 'd, yyyy')}`
    }
    case 'day':
      return format(d, 'EEEE, MMM d, yyyy')
    case 'timeline': {
      const { from, to } = visibleRange('timeline', date, zoom)
      return `${format(parseISODate(from), 'MMM yyyy')} – ${format(parseISODate(to), 'MMM yyyy')}`
    }
    case 'year':
      return format(d, 'yyyy')
  }
}

/** The month containing `date` as Monday-first weeks of ISO dates (4 to 6 rows). */
export function monthGrid(date: string): string[][] {
  const { from, to } = visibleRange('month', date, 'quarter')
  const days = eachDayOfInterval({ start: parseISODate(from), end: parseISODate(to) }).map(toISODate)
  const weeks: string[][] = []
  for (let i = 0; i < days.length; i += 7) weeks.push(days.slice(i, i + 7))
  return weeks
}

/** Days between two ISO dates (b − a), immune to DST because both are local midnights. */
export function daysBetween(a: string, b: string): number {
  return Math.round((parseISODate(b).getTime() - parseISODate(a).getTime()) / 86_400_000)
}

export const addDaysISO = (date: string, n: number) => toISODate(addDays(parseISODate(date), n))
export const mondayOf = (date: string) => toISODate(startOfWeek(parseISODate(date), WEEK))
