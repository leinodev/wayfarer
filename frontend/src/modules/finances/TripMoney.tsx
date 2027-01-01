import type { SlotProps } from '@/modules/types'

import { TRIP_KIND, useTripMoney } from './api'
import { formatMoney } from './money'

/** "Spent € · Earned €" on a trip row, in the base currency. Hidden when no money is bound. */
export function TripMoney({ kind, entityId }: SlotProps['EntityPanel']) {
  const money = useTripMoney(kind === TRIP_KIND ? entityId : undefined)
  const data = money.data
  if (kind !== TRIP_KIND || !data || data.items.length === 0) return null
  const base = data.base_currency
  return (
    <span className="text-xs tabular text-fg-muted">
      {`Spent ${formatMoney(data.spent, base)} · Earned ${formatMoney(data.earned, base)}`}
      {data.missing_rates > 0 && ` · ${data.missing_rates} without a rate`}
    </span>
  )
}
