import { addMonths, endOfMonth, format, startOfMonth } from 'date-fns'

/** Local calendar date as `yyyy-MM-dd`. Never use toISOString() for dates: it shifts through UTC. */
export function toISODate(date: Date): string {
  return format(date, 'yyyy-MM-dd')
}

/** Parse `yyyy-MM-dd` as local midnight of that day. */
export function parseISODate(value: string): Date {
  const [y, m, d] = value.split('-').map(Number)
  return new Date(y, m - 1, d)
}

/** Today's calendar date (`yyyy-MM-dd`) in the given IANA timezone. */
export function todayIn(timeZone: string): string {
  return new Intl.DateTimeFormat('en-CA', {
    timeZone,
    year: 'numeric',
    month: '2-digit',
    day: '2-digit',
  }).format(new Date())
}

export function browserTimezone(): string {
  return Intl.DateTimeFormat().resolvedOptions().timeZone
}

/** First day of the month containing `iso`, as `yyyy-MM-dd`. */
export function monthOf(iso: string): string {
  return toISODate(startOfMonth(parseISODate(iso)))
}

export function shiftMonth(monthStart: string, months: number): string {
  return toISODate(addMonths(parseISODate(monthStart), months))
}

/** Inclusive range covering a month, never extending past `today`. */
export function monthRange(monthStart: string, today: string): { from: string; to: string } {
  const end = toISODate(endOfMonth(parseISODate(monthStart)))
  return { from: monthStart, to: end < today ? end : today }
}

/** "8 December 2026", in the browser's timezone. */
export function formatDay(iso: string): string {
  return new Intl.DateTimeFormat('en-GB', { day: 'numeric', month: 'long', year: 'numeric' }).format(
    new Date(iso),
  )
}
