import { useState, type FormEvent } from 'react'

import { ApiError, errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError, TextareaField, TextField } from '@/components/ui/Field'
import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { cn } from '@/lib/cn'

import { useCreateGroup, useUpdateGroup, type Group } from './api'
import { GROUP_COLORS, groupSwatch, type GroupColor } from './groupColors'

export function GroupDialog({
  open,
  onClose,
  group,
  onSaved,
}: {
  open: boolean
  onClose: () => void
  group?: Group
  onSaved?: (group: Group) => void
}) {
  return (
    <Dialog open={open} onClose={onClose} title={group ? 'Edit group' : 'New group'} size="sm">
      <GroupForm group={group} onClose={onClose} onSaved={onSaved} />
    </Dialog>
  )
}

function GroupForm({
  group,
  onClose,
  onSaved,
}: {
  group?: Group
  onClose: () => void
  onSaved?: (group: Group) => void
}) {
  const create = useCreateGroup()
  const update = useUpdateGroup()
  const mutation = group ? update : create
  const [name, setName] = useState(group?.name ?? '')
  const [description, setDescription] = useState(group?.description ?? '')
  const [color, setColor] = useState<GroupColor>((group?.color as GroupColor) ?? 'green')
  const [nameError, setNameError] = useState<string>()

  const serverNameError =
    mutation.error instanceof ApiError && mutation.error.status === 409
      ? 'You already have a group with this name'
      : fieldErrors(mutation.error).name
  const generalError =
    mutation.isError && !serverNameError ? errorMessage(mutation.error) : null

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!name.trim()) {
      setNameError('Give the group a name')
      return
    }
    const body = { name: name.trim(), description: description.trim() || null, color }
    const done = (saved: Group) => {
      onSaved?.(saved)
      onClose()
    }
    if (group) update.mutate({ id: group.id, ...body }, { onSuccess: done })
    else create.mutate(body, { onSuccess: done })
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <FormError message={generalError} />
      <TextField
        label="Name"
        value={name}
        maxLength={80}
        placeholder="e.g. Internship, Health, Study"
        error={nameError ?? serverNameError}
        onChange={(e) => {
          setName(e.target.value)
          setNameError(undefined)
        }}
      />
      <TextareaField
        label="Description"
        hint="Optional."
        value={description}
        onChange={(e) => setDescription(e.target.value)}
      />
      <SegmentedControl
        name="group-color"
        legend="Color"
        value={color}
        onChange={setColor}
        itemClassName="size-9 justify-center px-0"
        options={GROUP_COLORS.map((c) => ({
          value: c,
          label: c,
          content: <span className={cn('size-4 rounded-full', groupSwatch[c])} />,
        }))}
      />
      <div className="mt-1 flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" loading={mutation.isPending}>
          {group ? 'Save group' : 'Create group'}
        </Button>
      </div>
    </form>
  )
}
