import { describe, expect, it } from 'vitest'

import { monthGrid, step, viewTitle, visibleRange } from './calendarDates'

describe('visibleRange', () => {
  it('pads a month to whole Monday-first weeks', () => {
    expect(visibleRange('month', '2026-11-07', 'quarter')).toEqual({ from: '2026-10-26', to: '2026-12-06' })
  })

  it('covers six weeks when the month needs them', () => {
    // Nov 2026 starts on a Sunday: Mon Oct 26 … Sun Dec 6 is six rows
    expect(monthGrid('2026-11-30')).toHaveLength(6)
    // Feb 2027 starts on a Monday and has 28 days: exactly four rows
    expect(monthGrid('2027-02-10')).toHaveLength(4)
  })

  it('gives the week and the day view their Monday–Sunday week', () => {
    expect(visibleRange('week', '2026-11-07', 'quarter')).toEqual({ from: '2026-11-02', to: '2026-11-08' })
    expect(visibleRange('day', '2026-11-02', 'quarter')).toEqual({ from: '2026-11-02', to: '2026-11-08' })
  })

  it('sizes the timeline by zoom', () => {
    expect(visibleRange('timeline', '2026-11-07', 'month')).toEqual({ from: '2026-10-01', to: '2026-12-31' })
    expect(visibleRange('timeline', '2026-11-07', 'quarter')).toEqual({ from: '2026-10-01', to: '2027-03-31' })
    expect(visibleRange('timeline', '2026-11-07', 'year')).toEqual({ from: '2026-09-01', to: '2027-08-31' })
  })

  it('covers the whole calendar year for the year view', () => {
    expect(visibleRange('year', '2028-06-15', 'quarter')).toEqual({ from: '2028-01-01', to: '2028-12-31' })
  })
})

describe('step', () => {
  it('moves by the unit of the view', () => {
    expect(step('month', '2026-12-15', 'quarter', 1)).toBe('2027-01-15')
    expect(step('month', '2026-03-31', 'quarter', -1)).toBe('2026-02-28')
    expect(step('week', '2026-11-07', 'quarter', 1)).toBe('2026-11-14')
    expect(step('day', '2026-12-31', 'quarter', 1)).toBe('2027-01-01')
    expect(step('year', '2026-11-07', 'quarter', -1)).toBe('2025-11-07')
  })

  it('moves the timeline by part of its zoom', () => {
    expect(step('timeline', '2026-11-07', 'month', 1)).toBe('2026-12-07')
    expect(step('timeline', '2026-11-07', 'quarter', 1)).toBe('2027-02-07')
    expect(step('timeline', '2026-11-07', 'year', -1)).toBe('2026-05-07')
  })
})

describe('viewTitle', () => {
  it('names what is on screen', () => {
    expect(viewTitle('month', '2026-11-07', 'quarter')).toBe('November 2026')
    expect(viewTitle('week', '2026-11-07', 'quarter')).toBe('Nov 2 – 8, 2026')
    expect(viewTitle('week', '2026-10-28', 'quarter')).toBe('Oct 26 – Nov 1, 2026')
    expect(viewTitle('week', '2026-12-30', 'quarter')).toBe('Dec 28, 2026 – Jan 3, 2027')
    expect(viewTitle('day', '2026-11-07', 'quarter')).toBe('Saturday, Nov 7, 2026')
    expect(viewTitle('timeline', '2026-11-07', 'quarter')).toBe('Oct 2026 – Mar 2027')
    expect(viewTitle('year', '2026-11-07', 'quarter')).toBe('2026')
  })
})

describe('monthGrid', () => {
  it('lists Monday-first weeks of distinct dates, even across a DST change', () => {
    const weeks = monthGrid('2026-10-14') // Berlin leaves summer time on Sun Oct 25
    expect(weeks[0]).toEqual(['2026-09-28', '2026-09-29', '2026-09-30', '2026-10-01', '2026-10-02', '2026-10-03', '2026-10-04'])
    const days = weeks.flat()
    expect(new Set(days).size).toBe(days.length)
    expect(weeks.find((w) => w.includes('2026-10-25'))).toEqual([
      '2026-10-19',
      '2026-10-20',
      '2026-10-21',
      '2026-10-22',
      '2026-10-23',
      '2026-10-24',
      '2026-10-25',
    ])
  })

  it('handles leap years', () => {
    expect(monthGrid('2028-02-10').flat()).toContain('2028-02-29')
  })
})
