import { useId } from 'react'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { FormError } from '@/components/ui/Field'

import { useFinanceReminders, useMarkOccurrence, type FinReminder } from './api'
import { formatMoney } from './money'

function when(days: number): string {
  if (days === 0) return 'due today'
  if (days === 1) return 'due tomorrow'
  if (days > 1) return `due in ${days} days`
  return days === -1 ? 'overdue 1 day' : `overdue ${-days} days`
}

/** Today's bills: advance reminders, what is due, and what is overdue. Hidden when there are none. */
export function TodayBills() {
  const reminders = useFinanceReminders()
  const mark = useMarkOccurrence()
  const id = useId()
  if (!reminders.data?.length) return null

  const act = (r: FinReminder, status: 'paid' | 'skipped') => mark.mutate({ itemId: r.item_id, date: r.occurs_on, status })

  return (
    <Card className="p-4">
      <section aria-labelledby={id} className="flex flex-col gap-2">
        <h2 id={id} className="text-sm font-semibold">
          Bills
        </h2>
        <FormError message={mark.isError ? errorMessage(mark.error) : null} />
        <ul className="flex flex-col">
          {reminders.data.map((r) => (
            <li
              key={`${r.item_id}:${r.occurs_on}`}
              aria-label={r.title}
              className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-border py-2 first:border-t-0"
            >
              <span className="font-medium">{r.title}</span>
              <span className="tabular">{formatMoney(r.amount, r.currency)}</span>
              <span className={r.days < 0 ? 'text-sm text-red-300' : 'text-sm text-fg-muted'}>{when(r.days)}</span>
              <span className="ml-auto flex gap-1">
                <Button size="sm" variant="secondary" aria-label={`Mark ${r.title} paid`} disabled={mark.isPending} onClick={() => act(r, 'paid')}>
                  Mark paid
                </Button>
                <Button size="sm" variant="ghost" aria-label={`Skip ${r.title}`} disabled={mark.isPending} onClick={() => act(r, 'skipped')}>
                  Skip
                </Button>
              </span>
            </li>
          ))}
        </ul>
      </section>
    </Card>
  )
}
