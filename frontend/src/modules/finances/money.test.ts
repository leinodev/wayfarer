import { describe, expect, it } from 'vitest'

import { formatMoney, signedMoney } from './money'

describe('money', () => {
  it('formats amounts in their currency', () => {
    expect(formatMoney(900, 'EUR')).toBe(new Intl.NumberFormat(undefined, { style: 'currency', currency: 'EUR' }).format(900))
    expect(formatMoney(null, 'EUR')).toBe('—')
  })

  it('signs incomes and expenses', () => {
    expect(signedMoney(2400, 'EUR', 'income').startsWith('+')).toBe(true)
    expect(signedMoney(900, 'EUR', 'expense').startsWith('−')).toBe(true)
  })
})
