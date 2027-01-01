import type { Frequency, ItemKind } from './api'

const formatters = new Map<string, Intl.NumberFormat>()

/** An amount in its currency, in the reader's locale. */
export function formatMoney(amount: number | null | undefined, currency: string): string {
  if (amount === null || amount === undefined) return '—'
  let fmt = formatters.get(currency)
  if (!fmt) {
    fmt = new Intl.NumberFormat(undefined, { style: 'currency', currency })
    formatters.set(currency, fmt)
  }
  return fmt.format(amount)
}

/** "+€2,400.00" for income, "−€900.00" for an expense. */
export function signedMoney(amount: number, currency: string, kind: ItemKind): string {
  return `${kind === 'income' ? '+' : '−'}${formatMoney(Math.abs(amount), currency)}`
}

export const FREQUENCIES: { value: Frequency; label: string }[] = [
  { value: 'once', label: 'One-time' },
  { value: 'weekly', label: 'Weekly' },
  { value: 'biweekly', label: 'Every 2 weeks' },
  { value: 'monthly', label: 'Monthly' },
  { value: 'quarterly', label: 'Quarterly' },
  { value: 'semiannual', label: 'Every 6 months' },
  { value: 'annual', label: 'Yearly' },
]

export const frequencyLabel = (f: Frequency) => FREQUENCIES.find((o) => o.value === f)?.label ?? f
