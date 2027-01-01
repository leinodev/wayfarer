import { cn } from '@/lib/cn'
import type { CalendarExtra, ExtraLayer } from '@/modules/types'

const TONE: Record<CalendarExtra['tone'], string> = {
  income: 'text-green-300',
  expense: 'text-red-300',
  neutral: 'text-fg-muted',
}

export const STATUS_LABEL: Record<NonNullable<CalendarExtra['status']>, string> = {
  paid: 'Paid',
  skipped: 'Skipped',
  due: 'Due',
  overdue: 'Overdue',
  upcoming: 'Upcoming',
}

export type DayExtra = { layer: string; extra: CalendarExtra }

export function extrasOn(layers: ExtraLayer[], day: string): DayExtra[] {
  return layers.flatMap((l) => l.extras.filter((e) => e.date === day).map((extra) => ({ layer: l.label, extra })))
}

const settled = (e: CalendarExtra) => e.status === 'paid' || e.status === 'skipped'

export function extraClass(e: CalendarExtra) {
  return cn('truncate', TONE[e.tone], settled(e) && 'line-through opacity-70')
}
