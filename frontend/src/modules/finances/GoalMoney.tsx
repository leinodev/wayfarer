import { useId } from 'react'
import { Link } from 'react-router'

import { Card } from '@/components/ui/Card'

import { useFinanceItems, useFinanceSettings } from './api'
import { formatMoney, frequencyLabel, signedMoney } from './money'

/** Incomes and expenses bound to a goal, with their recurring net per month. Hidden when none. */
export function GoalMoney({ goalId }: { goalId: string }) {
  const items = useFinanceItems({ goalId })
  const settings = useFinanceSettings()
  const id = useId()
  if (!items.data?.length) return null
  const base = settings.data?.base_currency ?? 'EUR'
  const net = items.data.reduce((sum, i) => sum + (i.monthly_base ?? 0) * (i.kind === 'income' ? 1 : -1), 0)

  return (
    <Card className="p-4">
      <section aria-labelledby={id} className="flex flex-col gap-2">
        <div className="flex items-baseline gap-3">
          <h2 id={id} className="text-sm font-semibold">
            Money
          </h2>
          <span className="text-sm tabular text-fg-muted">{`${net >= 0 ? '+' : '−'}${formatMoney(Math.abs(net), base)} / month`}</span>
          <Link to="/finances?tab=items" className="ml-auto text-sm font-medium text-green-400 hover:text-green-300">
            Open in Finances
          </Link>
        </div>
        <ul className="flex flex-col text-sm">
          {items.data.map((i) => (
            <li key={i.id} className="flex gap-3 py-1">
              <Link to={`/finances?tab=items&item=${i.id}`} className="truncate hover:text-green-300">
                {i.title}
              </Link>
              <span className={i.kind === 'income' ? 'tabular text-green-300' : 'tabular text-red-300'}>
                {signedMoney(i.amount, i.currency, i.kind)}
              </span>
              <span className="text-fg-muted">{frequencyLabel(i.frequency)}</span>
            </li>
          ))}
        </ul>
      </section>
    </Card>
  )
}
