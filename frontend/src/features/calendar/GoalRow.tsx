import { ProgressBar } from '@/components/ui/ProgressBar'
import { groupSwatch } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'
import { Badge } from '@/components/ui/Badge'

import type { CalendarGoal } from './api'
import { goalLabel, riskBadge, spanText } from './calendarText'
import type { Topic } from './viewProps'

/** One goal as a list row: opens the goal popover; progress is shown against the expected pace. */
export function GoalRow({
  goal,
  topic,
  onOpen,
  progress = true,
}: {
  goal: CalendarGoal
  topic: Topic | undefined
  onOpen: (g: CalendarGoal) => void
  progress?: boolean
}) {
  const badge = riskBadge(goal)
  return (
    <li>
      <button
        type="button"
        aria-label={goalLabel(goal)}
        onClick={() => onOpen(goal)}
        className="flex w-full flex-col gap-2 rounded-lg px-3 py-2.5 text-left hover:bg-surface-2"
      >
        <span className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <span aria-hidden className={cn('size-2 shrink-0 rounded-full', topic ? groupSwatch[topic.color] : 'bg-slate')} />
          <span className="truncate text-sm font-medium">{goal.title}</span>
          <span className="text-xs text-fg-muted">{spanText(goal)}</span>
          {badge && <Badge tone={badge.tone}>{badge.text}</Badge>}
        </span>
        {progress && goal.kind !== 'habit' && (
          <span className="flex items-center gap-3 pl-5">
            <ProgressBar value={goal.progress} expected={goal.expected_progress} label="" size="sm" decorative className="max-w-56" />
            <span className="text-xs text-fg-muted tabular">{goal.progress_label}</span>
          </span>
        )}
      </button>
    </li>
  )
}
