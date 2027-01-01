import { useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError, SelectField, TextareaField, TextField } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { useToday } from '@/features/auth/api'
import { useGoals } from '@/features/goals/api'
import { useGroups } from '@/features/groups/api'

import { useIncrementEntry } from './api'

const MEMORY_KEY = 'wayfarer.quicklog'

/** The last goal logged and the last amount per goal. Ids and numbers only, never titles. */
type Memory = { goalId?: string; amounts: Record<string, number> }

function recall(): Memory {
  try {
    const raw = JSON.parse(localStorage.getItem(MEMORY_KEY) ?? 'null') as Partial<Memory> | null
    if (raw && typeof raw === 'object') {
      return { goalId: typeof raw.goalId === 'string' ? raw.goalId : undefined, amounts: { ...raw.amounts } }
    }
  } catch {
    // Unreadable or blocked storage: start fresh.
  }
  return { amounts: {} }
}

function remember(goalId: string, amount: number) {
  const memory = recall()
  try {
    localStorage.setItem(MEMORY_KEY, JSON.stringify({ goalId, amounts: { ...memory.amounts, [goalId]: amount } }))
  } catch {
    // Private mode: nothing to remember with.
  }
}

export function QuickLogDialog({
  open,
  onClose,
  defaultGoalId,
}: {
  open: boolean
  onClose: () => void
  defaultGoalId?: string
}) {
  return (
    <Dialog open={open} onClose={onClose} title="Log progress">
      <QuickLogForm onClose={onClose} defaultGoalId={defaultGoalId} />
    </Dialog>
  )
}

function QuickLogForm({ onClose, defaultGoalId }: { onClose: () => void; defaultGoalId?: string }) {
  const today = useToday()
  const goals = useGoals({ status: 'active' })
  const groups = useGroups()
  const increment = useIncrementEntry()
  const [memory] = useState(recall)
  const [goalId, setGoalId] = useState(defaultGoalId ?? memory.goalId ?? '')
  const [date, setDate] = useState(today)
  // null: not typed yet, so the goal's remembered amount (or 1) applies.
  const [typedAmount, setAmount] = useState<string | null>(null)
  const [note, setNote] = useState('')
  const [amountError, setAmountError] = useState<string>()

  if (goals.isPending || groups.isPending) return <Spinner />
  // Only goals in visible (non-archived) groups can be picked, and only they can be logged to.
  const sections = (groups.data ?? [])
    .map((group) => ({ group, goals: (goals.data ?? []).filter((g) => g.group_id === group.id) }))
    .filter((s) => s.goals.length > 0)
  const selectable = sections.flatMap((s) => s.goals)
  if (selectable.length === 0) {
    return (
      <p className="text-sm text-fg-muted">
        You have no active goals yet.{' '}
        <Link to="/goals" onClick={onClose} className="font-medium text-green-400 hover:text-green-300">
          Create one
        </Link>{' '}
        to start logging.
      </p>
    )
  }

  const selected = selectable.find((g) => g.id === goalId) ?? selectable[0]
  const amount = typedAmount ?? String(memory.amounts[selected.id] ?? 1)
  const serverErrors = fieldErrors(increment.error)
  const general =
    increment.isError && Object.keys(serverErrors).length === 0 ? errorMessage(increment.error) : null

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const delta = Number(amount)
    if (!(delta > 0)) {
      setAmountError('Enter an amount above 0')
      return
    }
    increment.mutate(
      { goalId: selected.id, date, delta, note: note.trim() || null },
      {
        onSuccess: () => {
          remember(selected.id, delta)
          onClose()
        },
      },
    )
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <FormError message={general} />
      {/* Goals load after the dialog opens, so focus the picker once it exists. */}
      <SelectField label="Goal" autoFocus value={selected.id} onChange={(e) => {
          setGoalId(e.target.value)
          setAmount(null)
        }}>
        {sections.map(({ group, goals: inGroup }) => (
          <optgroup key={group.id} label={group.name}>
            {inGroup.map((g) => (
              <option key={g.id} value={g.id}>
                {g.title}
              </option>
            ))}
          </optgroup>
        ))}
      </SelectField>
      <div className="grid grid-cols-2 gap-3">
        <TextField
          label="Date"
          type="date"
          max={today}
          value={date}
          error={serverErrors.entry_date}
          onChange={(e) => setDate(e.target.value)}
        />
        <div className="flex items-end gap-2">
          <TextField
            label="Amount"
            type="number"
            inputMode="decimal"
            step="any"
            min={0}
            value={amount}
            error={amountError ?? serverErrors.delta}
            onChange={(e) => {
              setAmount(e.target.value)
              setAmountError(undefined)
            }}
          />
          {selected.unit && <span className="pb-2.5 text-sm text-fg-muted">{selected.unit}</span>}
        </div>
      </div>
      <TextareaField label="Note" hint="Optional." value={note} onChange={(e) => setNote(e.target.value)} />
      <p className="text-xs text-fg-muted">
        Adds to anything already logged on that day. Edit or remove past days from the goal page.
      </p>
      <div className="flex justify-end gap-2">
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" loading={increment.isPending}>
          Log progress
        </Button>
      </div>
    </form>
  )
}
