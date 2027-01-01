import { afterEach, describe, expect, it, vi } from 'vitest'

import { browserTimezone, parseISODate, toISODate, todayIn } from './dates'

describe('todayIn', () => {
  afterEach(() => vi.useRealTimers())

  it("returns the calendar date in the user's timezone", () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date('2026-10-12T23:30:00Z'))
    expect(todayIn('Asia/Tokyo')).toBe('2026-10-13')
    expect(todayIn('America/Los_Angeles')).toBe('2026-10-12')
  })
})

describe('toISODate', () => {
  it('formats the local calendar date, never shifting through UTC', () => {
    expect(toISODate(new Date(2026, 9, 12, 23, 59))).toBe('2026-10-12')
    expect(toISODate(new Date(2026, 0, 1, 0, 0))).toBe('2026-01-01')
  })
})

describe('parseISODate', () => {
  it('parses to local midnight of that calendar day', () => {
    const d = parseISODate('2026-10-12')
    expect([d.getFullYear(), d.getMonth(), d.getDate(), d.getHours()]).toEqual([2026, 9, 12, 0])
  })

  it('round-trips with toISODate', () => {
    expect(toISODate(parseISODate('2026-02-28'))).toBe('2026-02-28')
  })
})

describe('browserTimezone', () => {
  it('returns an IANA zone name', () => {
    expect(browserTimezone()).toBe(Intl.DateTimeFormat().resolvedOptions().timeZone)
  })
})
