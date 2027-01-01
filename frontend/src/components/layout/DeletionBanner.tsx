import { CalendarX } from 'lucide-react'

import { errorMessage } from '@/api/client'
import { useCancelDeletion, useMe } from '@/features/auth/api'
import { formatDay } from '@/lib/dates'

/** Shown while the account waits out its deletion grace period. */
export function DeletionBanner() {
  const me = useMe()
  const cancel = useCancelDeletion()
  const scheduled = me.data?.deletion_scheduled_for
  if (!scheduled && !cancel.isSuccess) return null
  return (
    <div
      role="status"
      aria-label="Account deletion"
      className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-red-500/40 bg-red-900 px-3 py-2 text-sm text-red-300"
    >
      <CalendarX aria-hidden className="size-4 shrink-0" />
      {cancel.isSuccess ? (
        <span className="flex-1">Your account will not be deleted.</span>
      ) : (
        <>
          <span className="flex-1">
            Your account and everything in it will be deleted on {formatDay(scheduled ?? '')}.
          </span>
          {cancel.isError ? (
            <span>{errorMessage(cancel.error)}</span>
          ) : (
            <button
              type="button"
              disabled={cancel.isPending}
              onClick={() => cancel.mutate()}
              className="font-medium underline underline-offset-2 hover:text-red-200"
            >
              Cancel deletion
            </button>
          )}
        </>
      )}
    </div>
  )
}
