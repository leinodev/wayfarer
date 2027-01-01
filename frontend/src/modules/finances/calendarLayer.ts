import type { CalendarExtra, ModuleManifest } from '@/modules/types'

import { fetchFinanceCalendar } from './api'
import { signedMoney } from './money'

/** Money on the core calendar: each occurrence, signed by kind and linking to its item. */
export const calendarLayer: NonNullable<ModuleManifest['calendarLayer']> = {
  label: 'Money',
  fetch: async (from, to) =>
    (await fetchFinanceCalendar(from, to)).map(
      (e): CalendarExtra => ({
        id: `${e.item_id}:${e.date}`,
        date: e.date,
        label: e.title,
        detail: signedMoney(e.amount, e.currency, e.kind),
        tone: e.kind,
        status: e.status,
        href: `/finances?tab=items&item=${e.item_id}`,
      }),
    ),
}
