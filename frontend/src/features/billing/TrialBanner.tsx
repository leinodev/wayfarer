import { Sparkles } from 'lucide-react'
import { useId, useState } from 'react'

import { Button } from '@/components/ui/Button'

import { daysUntil, trialEndsText, useBillingOn } from './api'
import { UpgradeDialog } from './UpgradeDialog'

const WARN_DAYS = 7

/** On Today in the trial's last week (from day 23 of 30). */
export function TrialBanner() {
  const billing = useBillingOn()
  const [open, setOpen] = useState(false)
  const id = useId()
  if (billing?.plan !== 'trial') return null
  const days = daysUntil(billing.trial_ends_at)
  if (days > WARN_DAYS) return null
  return (
    <section
      aria-labelledby={id}
      className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface px-4 py-3 text-sm"
    >
      <Sparkles aria-hidden className="size-4 text-green-400" />
      <h2 id={id} className="sr-only">
        Trial
      </h2>
      <p className="flex-1">
        Your Plus trial {trialEndsText(days)}. After that you keep all your data on the Free plan.
      </p>
      <Button size="sm" onClick={() => setOpen(true)}>
        Upgrade
      </Button>
      <UpgradeDialog open={open} onClose={() => setOpen(false)} />
    </section>
  )
}
