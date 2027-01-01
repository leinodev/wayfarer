import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { TextField } from '@/components/ui/Field'

import { useCreateArtefact } from './api'

type GoalLike = { id: string; title: string }

/** Create an artefact on a goal and open it. */
export function NewArtefactDialog({
  open,
  onClose,
  goal,
  initialTitle,
}: {
  open: boolean
  onClose: () => void
  goal: GoalLike
  initialTitle?: string
}) {
  return (
    <Dialog open={open} onClose={onClose} title="New artefact" description={`Notes, plans and files for ${goal.title}.`}>
      {/* Mounted per open, so the title starts fresh each time. */}
      <NewArtefactForm goal={goal} initialTitle={initialTitle} onClose={onClose} />
    </Dialog>
  )
}

function NewArtefactForm({ goal, initialTitle, onClose }: { goal: GoalLike; initialTitle?: string; onClose: () => void }) {
  const navigate = useNavigate()
  const create = useCreateArtefact()
  const [title, setTitle] = useState(initialTitle ?? `${goal.title} notes`.slice(0, 120))
  const error = create.error ? (fieldErrors(create.error).title ?? errorMessage(create.error)) : undefined

  function submit(e: FormEvent) {
    e.preventDefault()
    create.mutate(
      { goal_id: goal.id, title: title.trim(), body: '' },
      {
        onSuccess: (artefact) => {
          onClose()
          navigate(`/artefacts/${artefact.id}`)
        },
      },
    )
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-5">
      <TextField
        label="Title"
        value={title}
        maxLength={120}
        required
        onChange={(e) => setTitle(e.target.value)}
        error={error}
        hint="Other artefacts link here with [[this title]]."
      />
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" loading={create.isPending} disabled={!title.trim()}>
          Create
        </Button>
      </div>
    </form>
  )
}
