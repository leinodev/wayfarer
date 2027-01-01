/** Period choices for the globe; the server computes the dates in the user's timezone. */
export const PERIODS = [
  { value: 'all', label: 'All time' },
  { value: 'past_year', label: 'Last year' },
  { value: 'past_6m', label: 'Last 6 months' },
  { value: 'past_3m', label: 'Last 3 months' },
  { value: 'past_1m', label: 'Last month' },
  { value: 'past_2w', label: 'Last 2 weeks' },
  { value: 'past_week', label: 'Last week' },
  { value: 'next_week', label: 'Next week' },
  { value: 'next_2w', label: 'Next 2 weeks' },
  { value: 'next_1m', label: 'Next month' },
  { value: 'next_3m', label: 'Next 3 months' },
  { value: 'next_6m', label: 'Next 6 months' },
  { value: 'next_year', label: 'Next year' },
] as const

export type Period = (typeof PERIODS)[number]['value']
export const DEFAULT_PERIOD: Period = 'all'

export function asPeriod(raw: string | null): Period {
  return PERIODS.some((p) => p.value === raw) ? (raw as Period) : DEFAULT_PERIOD
}
