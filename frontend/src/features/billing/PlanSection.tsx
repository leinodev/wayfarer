import { useState } from 'react'
import { useSearchParams } from 'react-router'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError } from '@/components/ui/Field'
import { Notice, SettingsSection } from '@/features/settings/SettingsSection'

import { daysUntil, longDate, trialEndsText, useBillingOn, usePortal, type Billing } from './api'
import { UpgradeDialog } from './UpgradeDialog'

const PLAN_NAMES: Record<Billing['plan'], string> = {
  self_hosted: 'Self-hosted',
  trial: 'Plus trial',
  free: 'Free',
  plus: 'Plus',
  founder: 'Founder: Plus for life',
}

function Details({ billing }: { billing: Billing }) {
  if (billing.plan === 'trial') {
    const days = daysUntil(billing.trial_ends_at)
    return <p className="text-sm text-fg-muted">Trial {trialEndsText(days)} ({longDate(billing.trial_ends_at)}). No card needed until you upgrade.</p>
  }
  if (billing.plan === 'free') {
    const { limits, usage } = billing
    return (
      <ul className="flex flex-col gap-1 text-sm text-fg-muted">
        <li>
          {usage.open_goals} of {limits.open_goals} open goals
        </li>
        <li>
          {usage.storage_mb} of {limits.storage_mb} MB of files
        </li>
        <li>Insights use your last {limits.history_days} days</li>
      </ul>
    )
  }
  if (billing.plan === 'plus') {
    if (billing.cancel_at) return <p className="text-sm text-fg-muted">Ends on {longDate(billing.cancel_at)}. You keep your data on Free after that.</p>
    if (billing.current_period_end) return <p className="text-sm text-fg-muted">Renews on {longDate(billing.current_period_end)}.</p>
  }
  return null
}

function CheckoutOutcome() {
  const [params] = useSearchParams()
  const outcome = params.get('billing')
  if (outcome === 'success') return <Notice>Thanks! Plus is active.</Notice>
  if (outcome === 'cancelled') return <p className="text-sm text-fg-muted">Checkout cancelled. Nothing was charged.</p>
  return null
}

/** Settings > Plan. Renders nothing when billing is off (self-hosted). */
export function PlanSection() {
  const billing = useBillingOn()
  const portal = usePortal()
  const [upgrading, setUpgrading] = useState(false)
  if (!billing) return null
  const canUpgrade = billing.plan === 'trial' || billing.plan === 'free'
  return (
    <div id="plan" className="scroll-mt-6">
      <SettingsSection title="Plan">
        <CheckoutOutcome />
        <div className="flex flex-col gap-1">
          <p className="font-medium">{PLAN_NAMES[billing.plan]}</p>
          <Details billing={billing} />
        </div>
        {billing.status === 'past_due' && (
          <p role="alert" className="text-sm text-red-300">
            Your last payment failed. Update your card to keep Plus.
          </p>
        )}
        <FormError message={portal.isError ? errorMessage(portal.error) : null} />
        <div className="flex flex-wrap gap-3">
          {canUpgrade && <Button onClick={() => setUpgrading(true)}>Upgrade</Button>}
          {billing.has_customer && (
            <Button variant="secondary" loading={portal.isPending} onClick={() => portal.mutate()}>
              Manage billing
            </Button>
          )}
        </div>
        <UpgradeDialog open={upgrading} onClose={() => setUpgrading(false)} />
      </SettingsSection>
    </div>
  )
}
