import { Link } from 'react-router'

import { Badge } from '@/components/ui/Badge'
import { ProgressBar } from '@/components/ui/ProgressBar'
import { cn } from '@/lib/cn'
import { dueLabel } from '@/lib/format'

import type { Goal } from './api'
import { kindMeta, priorityBar, priorityMeta } from './goalMeta'
import { StatusBadge } from './StatusBadge'
import { STATUS_META } from './statusMeta'

export function GoalCard({
  goal,
  today,
  hiddenSubtasks = 0,
}: {
  goal: Goal
  today: string
  /** Subtasks folded away under this card in a tree. */
  hiddenSubtasks?: number
}) {
  const kind = kindMeta(goal.kind)
  const priority = priorityMeta(goal.priority)
  const due = goal.status === 'active' ? dueLabel(goal.deadline, today) : null
  const inactive = goal.status !== 'active'
  const subtasks = hiddenSubtasks > 0 ? `${hiddenSubtasks} subtask${hiddenSubtasks === 1 ? '' : 's'}` : null
  const label = [
    goal.title,
    `${priority.label} priority`,
    goal.progress_label,
    inactive ? STATUS_META[goal.status].label : null,
    inactive ? goal.status_note : null,
    due?.text,
    subtasks,
  ]
    .filter(Boolean)
    .join(', ')
  return (
    <Link
      to={`/goals/${goal.id}`}
      aria-label={label}
      className={cn(
        'group relative flex flex-col gap-3 overflow-hidden rounded-[10px] border border-border bg-surface p-4 pl-5 transition-colors hover:border-border-strong hover:bg-surface-2',
        inactive && 'opacity-60',
      )}
    >
      <span aria-hidden className={cn('absolute inset-y-0 left-0 w-1', priorityBar[goal.priority])} />
      <div className="flex items-start justify-between gap-3">
        <div className="flex min-w-0 items-center gap-2">
          <kind.icon aria-hidden className="size-4 shrink-0 text-fg-muted" />
          <span className="truncate font-medium">{goal.title}</span>
        </div>
        <Badge tone={priority.tone}>{priority.label}</Badge>
      </div>
      {inactive && goal.status_note && (
        <p className="truncate text-xs text-fg-muted" title={goal.status_note}>
          {goal.status_note}
        </p>
      )}
      <ProgressBar
        value={goal.progress}
        expected={goal.expected_progress}
        label=""
        size="sm"
        decorative
      />
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="text-fg-muted tabular">{goal.progress_label}</span>
        <span className="flex items-center gap-1.5">
          {subtasks && <Badge>{subtasks}</Badge>}
          <StatusBadge status={goal.status} />
          {due && <Badge tone={due.tone}>{due.text}</Badge>}
        </span>
      </div>
    </Link>
  )
}
