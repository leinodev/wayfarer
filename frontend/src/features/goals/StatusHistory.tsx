import { useId } from 'react'

import { Badge } from '@/components/ui/Badge'
import { Card } from '@/components/ui/Card'
import { formatDate } from '@/lib/format'

import type { GoalDetail } from './api'
import { STATUS_META } from './statusMeta'

/** Every status change with its reason, latest first. Hidden until there is one. */
export function StatusHistory({ goal }: { goal: GoalDetail }) {
  const headingId = useId()
  if (goal.status_history.length === 0) return null
  return (
    <Card>
      <section aria-labelledby={headingId}>
        <h2 id={headingId} className="mb-3 text-sm font-medium text-fg-muted">
          Status history
        </h2>
        <ol className="flex flex-col gap-3 text-sm">
          {goal.status_history.map((c) => (
            <li key={c.id} className="flex flex-col gap-0.5">
              <span className="flex flex-wrap items-center gap-2">
                <span className="text-xs text-fg-faint tabular">{formatDate(c.created_at.slice(0, 10))}</span>
                <span>
                  {STATUS_META[c.from_status].label} → {STATUS_META[c.to_status].label}
                </span>
                {c.automatic && <Badge>automatic</Badge>}
              </span>
              {c.comment && <span className="whitespace-pre-line text-fg-muted">{c.comment}</span>}
            </li>
          ))}
        </ol>
      </section>
    </Card>
  )
}
