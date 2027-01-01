import { ChevronDown } from 'lucide-react'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError, TextareaField } from '@/components/ui/Field'

import { useUpdateGoal, type GoalDetail } from './api'
import { OPEN_STATUSES, STATUS_META, STATUS_ORDER, type GoalStatus } from './statusMeta'

const MAX_REASON = 500

/** Sets any status; blocking, cancelling and failing ask why first. */
export function StatusMenu({ goal }: { goal: GoalDetail }) {
  const update = useUpdateGoal(goal.id)
  const [open, setOpen] = useState(false)
  const [asking, setAsking] = useState<GoalStatus | null>(null)
  const menuId = useId()
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    const onDown = (e: MouseEvent) => {
      if (box.current && !box.current.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('mousedown', onDown)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('mousedown', onDown)
    }
  }, [open])

  const choose = (status: GoalStatus) => {
    setOpen(false)
    if (STATUS_META[status].needsComment) {
      update.reset()
      setAsking(status)
    } else {
      update.mutate({ status })
    }
  }

  const errors = fieldErrors(update.error)
  const menuError = asking ? null : update.error ? (errors.status ?? errors.status_comment ?? errorMessage(update.error)) : null

  return (
    <div ref={box} className="relative">
      <Button
        variant="secondary"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? menuId : undefined}
        loading={update.isPending && !asking}
        onClick={() => setOpen((o) => !o)}
      >
        Status
        <ChevronDown aria-hidden className="size-4" />
      </Button>
      {open && (
        <div
          id={menuId}
          role="menu"
          aria-label="Set status"
          className="absolute right-0 z-20 mt-1 flex min-w-40 flex-col rounded-lg border border-border bg-surface-2 p-1 shadow-lg"
        >
          {STATUS_ORDER.filter((s) => s !== goal.status).map((s) => (
            <button
              key={s}
              type="button"
              role="menuitem"
              onClick={() => choose(s)}
              className="rounded-md px-3 py-1.5 text-left text-sm hover:bg-surface-3 focus-visible:bg-surface-3"
            >
              {STATUS_META[s].label}
              {STATUS_META[s].needsComment && '…'}
            </button>
          ))}
        </div>
      )}
      {menuError && (
        <div className="absolute right-0 z-10 mt-1 w-64">
          <FormError message={menuError} />
        </div>
      )}
      {asking && (
        <ReasonDialog
          status={asking}
          update={update}
          openSubtasks={goal.children.some((c) => OPEN_STATUSES.has(c.status))}
          onClose={() => setAsking(null)}
        />
      )}
    </div>
  )
}

function ReasonDialog({
  status,
  update,
  openSubtasks,
  onClose,
}: {
  status: GoalStatus
  update: ReturnType<typeof useUpdateGoal>
  openSubtasks: boolean
  onClose: () => void
}) {
  const [reason, setReason] = useState('')
  const label = STATUS_META[status].label
  const errors = fieldErrors(update.error)
  const general = update.error && !errors.status_comment ? (errors.status ?? errorMessage(update.error)) : null

  const submit = (e: FormEvent) => {
    e.preventDefault()
    update.mutate({ status, status_comment: reason.trim() }, { onSuccess: onClose })
  }

  return (
    <Dialog open title={`Mark as ${label.toLowerCase()}`} onClose={onClose} size="sm">
      <form onSubmit={submit} className="flex flex-col gap-4">
        <TextareaField
          label="Why?"
          value={reason}
          maxLength={MAX_REASON}
          required
          rows={3}
          error={errors.status_comment}
          hint="Shown with the status and kept in its history."
          onChange={(e) => setReason(e.target.value)}
        />
        {openSubtasks && (
          <p className="text-sm text-fg-muted">
            Its open subtasks are {STATUS_META[status].label.toLowerCase()} too, and come back when it's active again.
          </p>
        )}
        <FormError message={general} />
        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" disabled={!reason.trim()} loading={update.isPending}>
            Set {label}
          </Button>
        </div>
      </form>
    </Dialog>
  )
}
