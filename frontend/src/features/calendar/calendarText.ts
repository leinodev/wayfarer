/** Human-readable text shared by the calendar views (accessible names, badges). */
import { format } from 'date-fns'

import { parseISODate } from '@/lib/dates'
import { formatPercent, type Tone } from '@/lib/format'

import type { CalendarGoal } from './api'
import { riskOf } from './calendarModel'

export const short = (iso: string) => format(parseISODate(iso), 'MMM d')
export const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

/** "Oct 1 – Dec 15", "Oct 1 – Nov 7 (open-ended)", or a single day. */
export function spanText(g: CalendarGoal): string {
  const range = g.span_start === g.span_end ? short(g.span_start) : `${short(g.span_start)} – ${short(g.span_end)}`
  return g.open_ended ? `${range} (open-ended)` : range
}

/** Accessible name of a goal bar: its title followed by every fact the bar shows visually. */
export function goalLabel(g: CalendarGoal): string {
  const parts = [g.title, spanText(g)]
  if (g.overdue_days > 0) parts.push(`overdue by ${plural(g.overdue_days, 'day')}`)
  parts.push(`${formatPercent(g.progress)} done`)
  const risk = riskOf(g)
  if (risk === 'behind') parts.push(`behind pace by ${formatPercent(g.pace_gap ?? 0)}`)
  if (risk === 'on_track') parts.push('on track')
  return parts.join(', ')
}

export function riskBadge(g: CalendarGoal): { text: string; tone: Tone } | null {
  switch (riskOf(g)) {
    case 'overdue':
      return { text: `Overdue ${g.overdue_days}d`, tone: 'danger' }
    case 'behind':
      return { text: `Behind ${formatPercent(g.pace_gap ?? 0)}`, tone: 'warn' }
    case 'done':
      return { text: 'Done', tone: 'good' }
    default:
      return null
  }
}
