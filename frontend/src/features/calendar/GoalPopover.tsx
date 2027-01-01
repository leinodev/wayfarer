import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import { errorMessage, fieldErrors } from '@/api/client'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError, TextField } from '@/components/ui/Field'
import { ProgressBar } from '@/components/ui/ProgressBar'
import { useUpdateGoal } from '@/features/goals/api'
import { kindMeta, priorityMeta } from '@/features/goals/goalMeta'
import { groupSwatch } from '@/features/groups/groupColors'
import { QuickLogDialog } from '@/features/progress/QuickLogDialog'
import { cn } from '@/lib/cn'
import { dueLabel, formatPercent } from '@/lib/format'

import type { CalendarGoal } from './api'
import { riskBadge, spanText } from './calendarText'
import type { Topic } from './viewProps'

/** Goal summary with quick rescheduling. Saving refetches the calendar via invalidateGoalViews. */
export function GoalPopover({
  goal,
  topic,
  today,
  onClose,
}: {
  goal: CalendarGoal
  topic: Topic | undefined
  today: string
  onClose: () => void
}) {
  const [logging, setLogging] = useState(false)
  const update = useUpdateGoal(goal.id)
  const [start, setStart] = useState(goal.start_date)
  const [deadline, setDeadline] = useState(goal.deadline ?? '')
  const [errors, setErrors] = useState<Record<string, string>>({})

  // The log dialog replaces this one, so only one modal ever owns focus and Escape.
  if (logging) return <QuickLogDialog open onClose={onClose} defaultGoalId={goal.id} />

  const server = fieldErrors(update.error)
  const general = update.isError && Object.keys(server).length === 0 ? errorMessage(update.error) : null
  const kind = kindMeta(goal.kind)
  const priority = priorityMeta(goal.priority)
  const due = goal.status === 'active' ? dueLabel(goal.deadline, today) : null
  const risk = riskBadge(goal)

  const save = (next: { start_date: string; deadline: string | null }) => {
    const local: Record<string, string> = {}
    if (!next.start_date) local.start_date = 'Pick a start date'
    if (next.deadline && next.start_date && next.deadline < next.start_date)
      local.deadline = 'Deadline must be on or after the start'
    setErrors(local)
    if (Object.keys(local).length === 0) update.mutate(next, { onSuccess: onClose })
  }
  const submit = (e: FormEvent) => {
    e.preventDefault()
    save({ start_date: start, deadline: deadline || null })
  }

  return (
    <Dialog open onClose={onClose} title={goal.title} size="sm">
      <div className="flex flex-col gap-4">
        <div className="flex flex-wrap items-center gap-2 text-xs text-fg-muted">
          {topic && (
            <span className="flex items-center gap-1.5">
              <span aria-hidden className={cn('size-2 rounded-full', groupSwatch[topic.color])} />
              {topic.name}
            </span>
          )}
          <Badge>
            <kind.icon aria-hidden className="size-3" />
            {kind.label}
          </Badge>
          <Badge tone={priority.tone}>{priority.label}</Badge>
          {due && <Badge tone={due.tone}>{due.text}</Badge>}
          {risk && <Badge tone={risk.tone}>{risk.text}</Badge>}
        </div>
        <p className="text-sm text-fg-muted">{spanText(goal)}</p>
        {goal.kind !== 'habit' && (
          <div className="flex flex-col gap-1.5">
            <ProgressBar value={goal.progress} expected={goal.expected_progress} label={`${goal.title} progress`} />
            <p className="text-xs text-fg-muted tabular">
              {goal.progress_label}
              {goal.expected_progress != null && ` · expected ${formatPercent(goal.expected_progress)} by now`}
            </p>
          </div>
        )}
        <form noValidate onSubmit={submit} className="flex flex-col gap-3">
          <FormError message={general} />
          <div className="grid grid-cols-2 gap-3">
            <TextField
              label="Start"
              type="date"
              value={start}
              onChange={(e) => setStart(e.target.value)}
              error={errors.start_date ?? server.start_date}
            />
            <TextField
              label="Deadline"
              type="date"
              value={deadline}
              onChange={(e) => setDeadline(e.target.value)}
              error={errors.deadline ?? server.deadline}
            />
          </div>
          <div className="flex flex-wrap gap-2">
            <Button type="submit" size="sm" loading={update.isPending}>
              Save dates
            </Button>
            {goal.deadline && (
              <Button size="sm" variant="ghost" onClick={() => save({ start_date: start, deadline: null })}>
                Clear deadline
              </Button>
            )}
          </div>
        </form>
        <div className="flex flex-wrap gap-2 border-t border-border pt-4">
          <Link
            to={`/goals/${goal.id}`}
            className="inline-flex h-8 items-center rounded-lg border border-border bg-surface-2 px-3 text-sm hover:bg-surface-3"
          >
            Open goal
          </Link>
          {goal.status === 'active' && (
            <Button size="sm" variant="secondary" onClick={() => setLogging(true)}>
              Log progress
            </Button>
          )}
        </div>
      </div>
    </Dialog>
  )
}
