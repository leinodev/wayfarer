import { Lock } from 'lucide-react'
import { useId } from 'react'

import type { Schemas } from '@/api/client'

type Locked = Schemas['LockedInsightOut']

/** Analyzers that need more history: what they will show, when, and why not yet. */
export function LockedInsights({ items }: { items: Locked[] }) {
  const id = useId()
  if (items.length === 0) return null
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3">
      <div>
        <h2 id={id} className="text-lg font-semibold">
          Coming soon
        </h2>
        <p className="text-sm text-fg-muted">These need a few weeks of data before they mean anything.</p>
      </div>
      <ul className="grid gap-3 lg:grid-cols-3">
        {items.map((item) => (
          <li key={item.kind} className="flex flex-col gap-2 rounded-[10px] border border-dashed border-border p-4">
            <div className="flex items-center gap-2 text-sm font-medium">
              <Lock aria-hidden className="size-3.5 text-fg-faint" />
              {item.title}
            </div>
            <p className="text-xs font-medium text-green-400">
              {item.unlocks_in_days === 1 ? 'Unlocks in 1 day' : `Unlocks in ${item.unlocks_in_days} days`}
            </p>
            <p className="text-xs text-fg-muted">{item.reason}</p>
          </li>
        ))}
      </ul>
    </section>
  )
}
