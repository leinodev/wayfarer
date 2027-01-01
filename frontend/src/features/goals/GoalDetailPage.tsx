import { ArrowLeft, CheckCircle2, ChevronRight, Pencil, RotateCcw, SearchX, Trash2 } from 'lucide-react'
import { lazy, Suspense, useState, type ReactNode } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError } from '@/api/client'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { ConfirmDialog } from '@/components/ui/Dialog'
import { EmptyState } from '@/components/ui/EmptyState'
import { ProgressBar } from '@/components/ui/ProgressBar'
import { Spinner } from '@/components/ui/Spinner'
import { useMe } from '@/features/auth/api'
import { useGroups } from '@/features/groups/api'
import { groupSwatch, type GroupColor } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'
import { browserTimezone, todayIn } from '@/lib/dates'
import { dueLabel, formatDate, formatNumber, formatPercent } from '@/lib/format'
import { ModuleSlots } from '@/modules/ModuleSlots'

import { useDeleteGoal, useGoal, useUpdateGoal, type GoalDetail } from './api'
import { GoalArtefacts } from '@/features/artefacts/GoalArtefacts'
import { GoalInsights } from '@/features/insights/GoalInsights'
import { EntryHistory } from '@/features/progress/EntryHistory'

import { Checklist } from './Checklist'
import { Connections } from './Connections'
import { GoalDialog } from './GoalDialog'
import { CADENCES, EFFORTS, kindMeta, priorityMeta } from './goalMeta'
import { StatusHistory } from './StatusHistory'
import { StatusMenu } from './StatusMenu'
import { StatusBadge } from './StatusBadge'
import { Subtasks } from './Subtasks'

// Charts pull in Recharts; load them only when a goal page actually shows one.
const GoalBurnup = lazy(() => import('./GoalBurnup').then((m) => ({ default: m.GoalBurnup })))
// The graph pulls in d3; load it only on a goal page.
const LocalGraph = lazy(() => import('@/features/graph/LocalGraph').then((m) => ({ default: m.LocalGraph })))

export function GoalDetailPage() {
  const { goalId = '' } = useParams()
  const goal = useGoal(goalId)

  if (goal.isPending) return <Spinner />
  if (goal.isError) {
    const missing = goal.error instanceof ApiError && goal.error.status === 404
    return (
      <EmptyState
        icon={SearchX}
        title={missing ? 'Goal not found' : "Couldn't load this goal"}
        description={missing ? 'It may have been deleted.' : 'Please try again in a moment.'}
        action={
          <Link to="/goals" className="text-sm font-medium text-green-400 hover:text-green-300">
            Back to goals
          </Link>
        }
      />
    )
  }
  return <GoalView goal={goal.data} />
}

function GoalView({ goal }: { goal: GoalDetail }) {
  const navigate = useNavigate()
  const me = useMe()
  const groups = useGroups()
  const update = useUpdateGoal(goal.id)
  const remove = useDeleteGoal(goal.id)
  const [editing, setEditing] = useState(false)
  const [confirming, setConfirming] = useState(false)

  const group = groups.data?.find((g) => g.id === goal.group_id)
  const today = todayIn(me.data?.timezone ?? browserTimezone())
  const kind = kindMeta(goal.kind)
  const priority = priorityMeta(goal.priority)
  const due = goal.status === 'active' ? dueLabel(goal.deadline, today) : null
  const completed = goal.status === 'completed'

  return (
    <article className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <Link to="/goals" className="flex items-center gap-1.5 self-start text-sm text-fg-muted hover:text-fg">
          <ArrowLeft aria-hidden className="size-4" />
          Goals
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <nav aria-label="Breadcrumb" className="mb-2">
              <ol className="flex flex-wrap items-center gap-1 text-sm text-fg-muted">
                {group && (
                  <li>
                    <Link to={`/goals?group=${group.id}`} className="flex items-center gap-2 hover:text-fg">
                      <span aria-hidden className={cn('size-2 rounded-full', groupSwatch[group.color as GroupColor])} />
                      {group.name}
                    </Link>
                  </li>
                )}
                {goal.ancestors.map((ancestor) => (
                  <li key={ancestor.id} className="flex items-center gap-1">
                    <ChevronRight aria-hidden className="size-3.5 text-fg-faint" />
                    <Link to={`/goals/${ancestor.id}`} className="hover:text-fg">
                      {ancestor.title}
                    </Link>
                  </li>
                ))}
              </ol>
            </nav>
            <h1 className="text-2xl font-semibold tracking-tight">{goal.title}</h1>
            <div className="mt-2 flex flex-wrap items-center gap-2">
              <Badge>
                <kind.icon aria-hidden className="size-3" />
                {kind.label}
              </Badge>
              <Badge tone={priority.tone}>{priority.label}</Badge>
              <StatusBadge status={goal.status} />
              {due && <Badge tone={due.tone}>{due.text}</Badge>}
            </div>
            {goal.status !== 'active' && goal.status_note && (
              <p className="mt-2 max-w-prose whitespace-pre-line text-sm text-fg-muted">{goal.status_note}</p>
            )}
          </div>
          <div className="flex gap-2">
            <Button variant="secondary" onClick={() => setEditing(true)}>
              <Pencil aria-hidden className="size-4" />
              Edit
            </Button>
            {completed ? (
              <Button variant="secondary" loading={update.isPending} onClick={() => update.mutate({ status: 'active' })}>
                <RotateCcw aria-hidden className="size-4" />
                Reopen
              </Button>
            ) : (
              <Button loading={update.isPending} onClick={() => update.mutate({ status: 'completed' })}>
                <CheckCircle2 aria-hidden className="size-4" />
                Mark complete
              </Button>
            )}
            <StatusMenu goal={goal} />
            <Button variant="ghost" aria-label="Delete goal" onClick={() => setConfirming(true)}>
              <Trash2 aria-hidden className="size-4" />
            </Button>
          </div>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <div className="flex flex-col gap-4">
          <Card className="flex flex-col gap-4">
            <div className="flex items-end justify-between gap-3">
              <div>
                <p className="text-sm text-fg-muted">Progress</p>
                <p className="text-3xl font-semibold tabular">{formatPercent(goal.progress)}</p>
              </div>
              <p className="text-sm text-fg-muted tabular">{goal.progress_label}</p>
            </div>
            <ProgressBar value={goal.progress} expected={goal.expected_progress} label="Goal progress" />
            {goal.expected_progress != null && goal.expected_progress > 0 && (
              <p className="text-sm text-fg-muted">
                Expected {formatPercent(goal.expected_progress)} by now · you are at{' '}
                {formatPercent(goal.progress)}
              </p>
            )}
            {goal.progress_source === 'subtasks' && (
              <p className="text-sm text-fg-muted">
                The average of its subtasks. Your own steps don't count while subtasks do (on their own:{' '}
                {formatPercent(goal.own_progress)}).
              </p>
            )}
          </Card>

          {goal.why && (
            <Card>
              <h2 className="text-sm font-medium text-fg-muted">Why it matters</h2>
              <p className="mt-2 whitespace-pre-line">{goal.why}</p>
            </Card>
          )}

          {(goal.kind === 'milestone' || goal.steps.length > 0) && (
            <Card className="flex flex-col gap-3">
              <h2 className="text-sm font-medium text-fg-muted">
                Checklist
                {goal.steps_total > 0 && (
                  <span className="ml-2 tabular">
                    {goal.steps_done}/{goal.steps_total}
                  </span>
                )}
              </h2>
              <Checklist goalId={goal.id} steps={goal.steps} />
            </Card>
          )}

          <Subtasks goal={goal} today={today} />
          <GoalArtefacts goal={goal} />
          <ModuleSlots slot="GoalPanel" goalId={goal.id} />

          {goal.kind !== 'habit' && (
            <Suspense fallback={<Spinner />}>
              <GoalBurnup goalId={goal.id} />
            </Suspense>
          )}
          <GoalInsights goalId={goal.id} />
          <EntryHistory goal={goal} />
        </div>

        <div className="flex flex-col gap-4">
        <Card>
          <h2 className="mb-3 text-sm font-medium text-fg-muted">Details</h2>
          <dl className="flex flex-col gap-3 text-sm">
            {goal.kind === 'target' && goal.target_value != null && (
              <Detail term="Target">
                {formatNumber(goal.target_value)} {goal.unit}
              </Detail>
            )}
            {goal.kind === 'habit' && goal.cadence && (
              <Detail term="Rhythm">{rhythm(goal)}</Detail>
            )}
            {goal.deadline && (
              <Detail term="Deadline">
                <Link
                  to={`/calendar?view=timeline&date=${goal.deadline}`}
                  className="hover:text-green-300 hover:underline"
                >
                  {formatDate(goal.deadline)}
                </Link>
              </Detail>
            )}
            <Detail term="Started">{formatDate(goal.start_date)}</Detail>
            {goal.effort && (
              <Detail term="Effort">{EFFORTS.find((e) => e.value === goal.effort)?.label}</Detail>
            )}
            {goal.success_criteria && <Detail term="Done looks like">{goal.success_criteria}</Detail>}
            {goal.description && <Detail term="Notes">{goal.description}</Detail>}
            {goal.tags.length > 0 && (
              <Detail term="Tags">
                <span className="flex flex-wrap gap-1">
                  {goal.tags.map((t) => (
                    <Badge key={t}>#{t}</Badge>
                  ))}
                </span>
              </Detail>
            )}
          </dl>
        </Card>
        <Connections goal={goal} />
        <StatusHistory goal={goal} />
        <Suspense fallback={null}>
          <LocalGraph focusId={goal.id} hasArtefacts={goal.artefact_count > 0} />
        </Suspense>
        </div>
      </div>

      <GoalDialog open={editing} goal={goal} onClose={() => setEditing(false)} />
      <ConfirmDialog
        open={confirming}
        title={`Delete ${goal.title}?`}
        description={`This permanently deletes the goal and all its logged progress.${subtasksMove(goal, group?.name)}${artefactsKept(goal)}`}
        pending={remove.isPending}
        onClose={() => setConfirming(false)}
        onConfirm={() => remove.mutate(undefined, { onSuccess: () => navigate('/goals', { replace: true }) })}
      />
    </article>
  )
}

function Detail({ term, children }: { term: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      <dt className="text-xs text-fg-faint">{term}</dt>
      <dd className="whitespace-pre-line">{children}</dd>
    </div>
  )
}

function rhythm(goal: GoalDetail): string {
  const cadence = CADENCES.find((c) => c.value === goal.cadence)
  const base =
    goal.cadence === 'daily'
      ? 'Every day'
      : `${formatNumber(goal.cadence_target ?? 1)}× per ${cadence?.period}`
  return goal.min_daily_value ? `${base} · at least ${formatNumber(goal.min_daily_value)} ${goal.unit ?? ''}`.trim() : base
}

/** Deleting a goal moves its subtasks up one level; say where they will go. */
function artefactsKept(goal: GoalDetail): string {
  const n = goal.artefact_count
  if (n === 0) return ''
  return ` Its ${n === 1 ? 'artefact' : `${n} artefacts`} will be kept, unattached.`
}

function subtasksMove(goal: GoalDetail, groupName?: string): string {
  const n = goal.children.length
  if (n === 0) return ''
  const target = goal.ancestors.at(-1)?.title ?? groupName ?? 'the group'
  return ` Its ${n === 1 ? 'subtask' : `${n} subtasks`} will move up to ${target}.`
}

