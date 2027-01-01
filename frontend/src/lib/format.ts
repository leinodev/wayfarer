import { differenceInCalendarDays, format } from 'date-fns'

import { parseISODate } from './dates'

export type Tone = 'danger' | 'warn' | 'good' | 'neutral'

/** Days at or below which a deadline is "soon" (amber). */
const SOON_DAYS = 3

export function dueLabel(
  deadline: string | null | undefined,
  today: string,
): { text: string; tone: Tone } | null {
  if (!deadline) return null
  const days = differenceInCalendarDays(parseISODate(deadline), parseISODate(today))
  if (days < 0) {
    const n = -days
    return { text: `Overdue by ${n} day${n === 1 ? '' : 's'}`, tone: 'danger' }
  }
  if (days === 0) return { text: 'Due today', tone: 'warn' }
  if (days === 1) return { text: 'Due tomorrow', tone: 'warn' }
  return { text: `Due in ${days} days`, tone: days <= SOON_DAYS ? 'warn' : 'neutral' }
}

const numberFormat = new Intl.NumberFormat('en-US', { maximumFractionDigits: 2 })

export function formatNumber(value: number): string {
  return numberFormat.format(value)
}

export function formatPercent(fraction: number): string {
  return `${Math.round(fraction * 100)}%`
}

const oneDecimal = new Intl.NumberFormat('en-US', { maximumFractionDigits: 1 })
const BYTE_UNITS = ['KB', 'MB', 'GB']

/** 1,023 B · 1 KB · 1.2 MB (binary steps, like most file browsers). */
export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${numberFormat.format(bytes)} B`
  let value = bytes / 1024
  let unit = 0
  while (value >= 1024 && unit < BYTE_UNITS.length - 1) {
    value /= 1024
    unit += 1
  }
  return `${oneDecimal.format(value)} ${BYTE_UNITS[unit]}`
}

export function formatDate(iso: string): string {
  return format(parseISODate(iso), 'MMM d, yyyy')
}
