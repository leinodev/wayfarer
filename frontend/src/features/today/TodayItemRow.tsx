import { Check, CheckCircle2, Plus } from 'lucide-react'
import { Link } from 'react-router'

import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { ProgressBar } from '@/components/ui/ProgressBar'
import { useUpdateStep } from '@/features/goals/api'
import { kindMeta, priorityBar } from '@/features/goals/goalMeta'
import { groupSwatch, type GroupColor } from '@/features/groups/groupColors'
import { useIncrementEntry } from '@/features/progress/api'
import { cn } from '@/lib/cn'
import { formatNumber } from '@/lib/format'
import { useIsMobile } from '@/lib/useMediaQuery'

import type { TodayItem } from './api'

export function TodayItemRow({
  item,
  today,
  onLog,
}: {
  item: TodayItem
  today: string
  onLog: (goalId: string) => void
}) {
  const { goal, group } = item
  const kind = kindMeta(goal.kind)
  return (
    <li
      data-state={item.state}
      className={cn(
        'relative flex flex-col gap-3 overflow-hidden rounded-[10px] border border-border p-4 pl-5 sm:flex-row sm:items-center',
        item.state === 'overdue' && 'border-red-500/40',
        // Done rows recede by surface, not opacity: fading the text breaks contrast.
        item.state === 'habit_done' ? 'border-dashed bg-bg' : 'bg-surface',
      )}
    >
      <span aria-hidden className={cn('absolute inset-y-0 left-0 w-1', priorityBar[goal.priority])} />
      <div className="flex min-w-0 flex-1 flex-col gap-2">
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
          <kind.icon aria-hidden className="size-4 shrink-0 text-fg-muted" />
          <Link to={`/goals/${goal.id}`} className="truncate font-medium hover:text-green-300">
            {goal.title}
          </Link>
          <span className="flex items-center gap-1.5 text-xs text-fg-muted">
            <span aria-hidden className={cn('size-2 rounded-full', groupSwatch[group.color as GroupColor])} />
            {group.name}
          </span>
        </div>
        {item.reasons.length > 0 && (
          <div className="flex flex-wrap gap-1.5">
            {item.reasons.map((r) => (
              <Badge key={r.text} tone={r.tone}>
                {r.text}
              </Badge>
            ))}
          </div>
        )}
        <div className="flex items-center gap-3">
          <ProgressBar value={goal.progress} expected={goal.expected_progress} label="" size="sm" decorative className="max-w-56" />
          <span className="text-xs text-fg-muted tabular">{goal.progress_label}</span>
        </div>
      </div>
      <div className="shrink-0">
        <QuickAction item={item} today={today} onLog={onLog} />
      </div>
    </li>
  )
}

function QuickAction({
  item,
  today,
  onLog,
}: {
  item: TodayItem
  today: string
  onLog: (goalId: string) => void
}) {
  const { goal } = item
  const increment = useIncrementEntry()
  const completeStep = useUpdateStep(goal.id)
  // Thumbs need 44 px targets; a mouse is happy with the compact size.
  const size = useIsMobile() ? 'touch' : 'sm'
  const logButton = (
    <Button size={size} variant="secondary" aria-label={`Log progress for ${goal.title}`} onClick={() => onLog(goal.id)}>
      <Plus aria-hidden className="size-4" />
      Log
    </Button>
  )

  // Plain habits are a yes/no per day: one tap logs today.
  if (goal.kind === 'habit' && !goal.min_daily_value) {
    if (item.logged_today != null) {
      return (
        <span className="flex items-center gap-1.5 text-sm text-green-400">
          <CheckCircle2 aria-hidden className="size-4" />
          Logged today
        </span>
      )
    }
    return (
      <Button
        size={size}
        aria-label={`Mark ${goal.title} done for today`}
        loading={increment.isPending}
        onClick={() => increment.mutate({ goalId: goal.id, date: today, delta: 1, note: null })}
      >
        <Check aria-hidden className="size-4" />
        Done
      </Button>
    )
  }

  // Count habits (e.g. 8 glasses a day): most logs are "one more", so that's one tap.
  if (goal.kind === 'habit' && goal.min_daily_value) {
    return (
      <div className="flex items-center gap-2">
        <span className="text-xs text-fg-muted tabular">{formatNumber(item.logged_today ?? 0)} today</span>
        <Button
          size={size}
          aria-label={`Add 1 to ${goal.title}`}
          loading={increment.isPending}
          onClick={() => increment.mutate({ goalId: goal.id, date: today, delta: 1, note: null })}
        >
          +1
        </Button>
        {logButton}
      </div>
    )
  }

  if (goal.kind === 'milestone' && item.next_step) {
    const step = item.next_step
    return (
      <Button
        size={size}
        variant="secondary"
        aria-label={`Complete step: ${step.title}`}
        loading={completeStep.isPending}
        onClick={() => completeStep.mutate({ stepId: step.id, done: true })}
        className="max-w-60"
      >
        <Check aria-hidden className="size-4 shrink-0" />
        <span className="truncate">{step.title}</span>
      </Button>
    )
  }

  return logButton
}
