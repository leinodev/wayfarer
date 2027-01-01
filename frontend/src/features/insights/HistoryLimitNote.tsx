import { useId, useState } from 'react'

import { Button } from '@/components/ui/Button'
import { UpgradeDialog } from '@/features/billing/UpgradeDialog'

/** Free plan: only the last N days are analyzed (older data is kept, not deleted). */
export function HistoryLimitNote({ days }: { days: number }) {
  const id = useId()
  const [open, setOpen] = useState(false)
  return (
    <section aria-labelledby={id} className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface px-4 py-3 text-sm">
      <h2 id={id} className="sr-only">
        Free plan
      </h2>
      <p className="flex-1">
        The Free plan analyzes your last {days} days. Your older data is kept; Plus analyzes all of it.
      </p>
      <Button size="sm" variant="secondary" onClick={() => setOpen(true)}>
        Upgrade
      </Button>
      <UpgradeDialog open={open} onClose={() => setOpen(false)} />
    </section>
  )
}
