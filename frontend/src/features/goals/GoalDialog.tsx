import { Dialog } from '@/components/ui/Dialog'
import { Spinner } from '@/components/ui/Spinner'
import { useGroups } from '@/features/groups/api'
import { useModuleSavers } from '@/modules/useModuleSavers'

import { useCreateGoal, useGoals, useUpdateGoal, type GoalDetail } from './api'
import { GoalForm, type GoalPayload } from './GoalForm'

export function GoalDialog({
  open,
  onClose,
  goal,
  defaultGroupId,
  defaultParent,
  onCreated,
}: {
  open: boolean
  onClose: () => void
  goal?: GoalDetail
  defaultGroupId?: string
  /** Opens as "New subtask" under this goal. */
  defaultParent?: { id: string; title: string }
  onCreated?: (goal: GoalDetail) => void
}) {
  const title = goal ? 'Edit goal' : defaultParent ? 'New subtask' : 'New goal'
  return (
    <Dialog open={open} onClose={onClose} title={title} size="lg">
      {goal ? (
        <EditGoal goal={goal} onClose={onClose} />
      ) : (
        <CreateGoal
          defaultGroupId={defaultGroupId}
          defaultParent={defaultParent}
          onClose={onClose}
          onCreated={onCreated}
        />
      )}
    </Dialog>
  )
}

function CreateGoal({
  defaultGroupId,
  defaultParent,
  onClose,
  onCreated,
}: {
  defaultGroupId?: string
  defaultParent?: { id: string; title: string }
  onClose: () => void
  onCreated?: (goal: GoalDetail) => void
}) {
  const groups = useGroups()
  const goals = useGoals({})
  const create = useCreateGoal()
  const { registerSave, afterSave } = useModuleSavers()
  if (!groups.data || !goals.data) return <Spinner />
  const submit = (payload: GoalPayload) =>
    create.mutate(payload, {
      onSuccess: (goal) =>
        afterSave(goal.id, () => {
          onClose()
          onCreated?.(goal)
        }),
    })
  return (
    <GoalForm
      groups={groups.data}
      goals={goals.data}
      defaultGroupId={defaultGroupId}
      defaultParent={defaultParent}
      submitting={create.isPending}
      error={create.error}
      onSubmit={submit}
      onCancel={onClose}
      registerSave={registerSave}
    />
  )
}

function EditGoal({ goal, onClose }: { goal: GoalDetail; onClose: () => void }) {
  const groups = useGroups()
  const goals = useGoals({})
  const update = useUpdateGoal(goal.id)
  const { registerSave, afterSave } = useModuleSavers()
  if (!groups.data || !goals.data) return <Spinner />
  return (
    <GoalForm
      groups={groups.data}
      goals={goals.data}
      initial={goal}
      submitting={update.isPending}
      error={update.error}
      onSubmit={(payload) => update.mutate(payload, { onSuccess: () => afterSave(goal.id, onClose) })}
      onCancel={onClose}
      registerSave={registerSave}
    />
  )
}
