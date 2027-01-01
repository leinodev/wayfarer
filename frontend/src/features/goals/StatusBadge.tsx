import { Badge } from '@/components/ui/Badge'

import { STATUS_META, type GoalStatus } from './statusMeta'

/** Nothing for an active goal: only a status worth noticing gets a badge. */
export function StatusBadge({ status }: { status: GoalStatus }) {
  if (status === 'active') return null
  const meta = STATUS_META[status]
  return (
    <Badge tone={meta.tone} data-status={status}>
      {meta.label}
    </Badge>
  )
}
