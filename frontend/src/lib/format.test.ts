import { describe, expect, it } from 'vitest'

import { dueLabel, formatBytes, formatDate, formatNumber, formatPercent } from './format'

const TODAY = '2026-10-14'

describe('dueLabel', () => {
  it.each([
    ['2026-10-12', 'Overdue by 2 days', 'danger'],
    ['2026-10-13', 'Overdue by 1 day', 'danger'],
    ['2026-10-14', 'Due today', 'warn'],
    ['2026-10-15', 'Due tomorrow', 'warn'],
    ['2026-10-17', 'Due in 3 days', 'warn'],
    ['2026-10-24', 'Due in 10 days', 'neutral'],
  ])('%s → %s (%s)', (deadline, text, tone) => {
    expect(dueLabel(deadline, TODAY)).toEqual({ text, tone })
  })

  it('returns null without a deadline', () => {
    expect(dueLabel(null, TODAY)).toBeNull()
  })
})

describe('number formatting', () => {
  it('drops needless decimals', () => {
    expect(formatNumber(12)).toBe('12')
    expect(formatNumber(12.5)).toBe('12.5')
    expect(formatNumber(1234.567)).toBe('1,234.57')
  })

  it('formats fractions as whole percents', () => {
    expect(formatPercent(0.4)).toBe('40%')
    expect(formatPercent(0.555)).toBe('56%')
  })

  it('formats ISO dates for humans', () => {
    expect(formatDate('2026-10-14')).toBe('Oct 14, 2026')
  })
})

describe('formatBytes', () => {
  it.each([
    [0, '0 B'],
    [1023, '1,023 B'],
    [1024, '1 KB'],
    [1_234_567, '1.2 MB'],
    [26_214_400, '25 MB'],
  ])('%d → %s', (bytes, text) => {
    expect(formatBytes(bytes)).toBe(text)
  })
})
