import { FolderPlus, Pencil, Plus, Target, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useNavigate, useSearchParams } from 'react-router'

import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/Dialog'
import { EmptyState } from '@/components/ui/EmptyState'
import { ProgressBar } from '@/components/ui/ProgressBar'
import { Spinner } from '@/components/ui/Spinner'
import { useMe } from '@/features/auth/api'
import { useDeleteGroup, useGroups, type Group } from '@/features/groups/api'
import { GroupDialog } from '@/features/groups/GroupDialog'
import { groupSwatch, type GroupColor } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'
import { browserTimezone, todayIn } from '@/lib/dates'
import { formatPercent } from '@/lib/format'

import { useGoals } from './api'
import { GoalDialog } from './GoalDialog'
import { GoalTree } from './GoalTree'

type DialogState =
  | { type: 'none' }
  | { type: 'new-group' }
  | { type: 'edit-group'; group: Group }
  | { type: 'delete-group'; group: Group }
  | { type: 'new-goal' }

export function GoalsPage() {
  const groups = useGroups()
  const me = useMe()
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const [dialog, setDialog] = useState<DialogState>({ type: 'none' })
  const close = () => setDialog({ type: 'none' })
  const deleteGroup = useDeleteGroup()

  const list = groups.data ?? []
  const selected = list.find((g) => g.id === params.get('group')) ?? list[0]
  const goals = useGoals({ groupId: selected?.id }, Boolean(selected))
  const today = todayIn(me.data?.timezone ?? browserTimezone())
  const select = (id: string) => setParams({ group: id }, { replace: true })

  if (groups.isPending) return <Spinner />

  return (
    <section className="flex flex-col gap-6">
      <header className="flex items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Goals</h1>
          <p className="mt-1 text-sm text-fg-muted">Organize what you're working toward.</p>
        </div>
        {selected && (
          <Button onClick={() => setDialog({ type: 'new-goal' })}>
            <Plus aria-hidden className="size-4" />
            New goal
          </Button>
        )}
      </header>

      {list.length === 0 ? (
        <EmptyState
          icon={FolderPlus}
          title="Organize your goals into groups"
          description="Start with an area of your life, like Internship, Health or Study. Goals live inside groups."
          action={<Button onClick={() => setDialog({ type: 'new-group' })}>Create a group</Button>}
        />
      ) : (
        <div className="grid gap-6 md:grid-cols-[15rem_1fr]">
          <nav aria-label="Groups" className="flex flex-col gap-1">
            {list.map((g) => (
              <button
                key={g.id}
                type="button"
                aria-pressed={g.id === selected?.id}
                aria-label={groupLabel(g)}
                onClick={() => select(g.id)}
                className={cn(
                  'flex flex-col gap-2 rounded-lg px-3 py-2.5 text-left transition-colors',
                  g.id === selected?.id ? 'bg-surface-3' : 'hover:bg-surface-2',
                )}
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="flex min-w-0 items-center gap-2">
                    <span
                      aria-hidden
                      className={cn('size-2.5 shrink-0 rounded-full', groupSwatch[g.color as GroupColor])}
                    />
                    <span className="truncate text-sm font-medium">{g.name}</span>
                  </span>
                  <span className="text-xs text-fg-muted tabular">{g.goal_count}</span>
                </span>
                {g.avg_progress !== null && (
                  <span className="flex items-center gap-2">
                    <ProgressBar value={g.avg_progress} label="" size="sm" decorative />
                    <span className="text-[11px] text-fg-muted tabular">{formatPercent(g.avg_progress)}</span>
                  </span>
                )}
              </button>
            ))}
            <Button
              variant="ghost"
              size="sm"
              className="mt-1 justify-start"
              onClick={() => setDialog({ type: 'new-group' })}
            >
              <Plus aria-hidden className="size-4" />
              New group
            </Button>
          </nav>

          {selected && (
            <div className="flex min-w-0 flex-col gap-4">
              <div className="flex items-center justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="truncate text-lg font-semibold">{selected.name}</h2>
                  {selected.description && (
                    <p className="text-sm text-fg-muted">{selected.description}</p>
                  )}
                </div>
                <div className="flex shrink-0 gap-1">
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label="Edit group"
                    onClick={() => setDialog({ type: 'edit-group', group: selected })}
                  >
                    <Pencil aria-hidden className="size-4" />
                  </Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    aria-label="Delete group"
                    onClick={() => setDialog({ type: 'delete-group', group: selected })}
                  >
                    <Trash2 aria-hidden className="size-4" />
                  </Button>
                </div>
              </div>
              {goals.isPending ? (
                <Spinner />
              ) : goals.data && goals.data.length > 0 ? (
                <GoalTree goals={goals.data} today={today} />
              ) : (
                <EmptyState
                  icon={Target}
                  title={`No goals in ${selected.name} yet`}
                  description="Add a milestone, a target to reach, or a habit to keep."
                />
              )}
            </div>
          )}
        </div>
      )}

      <GroupDialog
        open={dialog.type === 'new-group' || dialog.type === 'edit-group'}
        group={dialog.type === 'edit-group' ? dialog.group : undefined}
        onClose={close}
        onSaved={(g) => select(g.id)}
      />
      <ConfirmDialog
        open={dialog.type === 'delete-group'}
        title={dialog.type === 'delete-group' ? `Delete ${dialog.group.name}?` : ''}
        description="This permanently deletes the group, its goals and all their logged progress."
        pending={deleteGroup.isPending}
        onClose={close}
        onConfirm={() =>
          dialog.type === 'delete-group' &&
          deleteGroup.mutate(dialog.group.id, {
            onSuccess: () => {
              setParams({}, { replace: true })
              close()
            },
          })
        }
      />
      <GoalDialog
        open={dialog.type === 'new-goal'}
        defaultGroupId={selected?.id}
        onClose={close}
        onCreated={(goal) => navigate(`/goals/${goal.id}`)}
      />
    </section>
  )
}

function groupLabel(g: Group): string {
  const goals = `${g.goal_count} goal${g.goal_count === 1 ? '' : 's'}`
  const avg = g.avg_progress === null ? '' : `, ${formatPercent(g.avg_progress)} average progress`
  return `${g.name}, ${goals}${avg}`
}
