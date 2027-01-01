import { useState, type FormEvent } from 'react'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError, SelectField } from '@/components/ui/Field'
import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { Spinner } from '@/components/ui/Spinner'
import { useGroups } from '@/features/groups/api'

import { useCreateLink, useGoals, type GoalDetail } from './api'
import { LINK_KINDS, linkMeta, type LinkKind } from './linkMeta'

export function LinkDialog({ open, onClose, goal }: { open: boolean; onClose: () => void; goal: GoalDetail }) {
  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Link a goal"
      description="Connect this goal to another one, in any group."
    >
      <LinkForm goal={goal} onClose={onClose} />
    </Dialog>
  )
}

function LinkForm({ goal, onClose }: { goal: GoalDetail; onClose: () => void }) {
  const groups = useGroups()
  const goals = useGoals({})
  const create = useCreateLink(goal.id)
  const [kind, setKind] = useState<LinkKind>('related')
  const [targetId, setTargetId] = useState('')
  const [targetError, setTargetError] = useState<string>()

  if (!groups.data || !goals.data) return <Spinner />

  const candidates = goals.data.filter((g) => g.id !== goal.id)
  const target = candidates.find((g) => g.id === targetId)
  const serverErrors = fieldErrors(create.error)
  const generalError =
    create.isError && Object.keys(serverErrors).length === 0 ? errorMessage(create.error) : null

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!targetId) {
      setTargetError('Choose a goal to link')
      return
    }
    create.mutate({ target_goal_id: targetId, kind }, { onSuccess: onClose })
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <FormError message={generalError} />
      <div className="flex flex-col gap-1.5">
        <SegmentedControl
          name="link-kind"
          legend="Relationship"
          value={kind}
          onChange={setKind}
          className="grid grid-cols-2 sm:grid-cols-4"
          itemClassName="justify-center"
          options={LINK_KINDS.map((k) => ({ value: k.value, label: k.label }))}
        />
        {serverErrors.kind && <p className="text-xs text-red-300">{serverErrors.kind}</p>}
      </div>
      <SelectField
        label="Goal"
        value={targetId}
        error={targetError ?? serverErrors.target_goal_id}
        onChange={(e) => {
          setTargetId(e.target.value)
          setTargetError(undefined)
        }}
      >
        <option value="">Choose a goal…</option>
        {groups.data.map((group) => {
          const inGroup = candidates.filter((g) => g.group_id === group.id)
          return inGroup.length === 0 ? null : (
            <optgroup key={group.id} label={group.name}>
              {inGroup.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.title}
                </option>
              ))}
            </optgroup>
          )
        })}
      </SelectField>
      {target && (
        <p className="text-sm text-fg-muted">
          {goal.title} {linkMeta(kind).outgoing} {target.title}
        </p>
      )}
      <div className="mt-1 flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" loading={create.isPending}>
          Link goal
        </Button>
      </div>
    </form>
  )
}
