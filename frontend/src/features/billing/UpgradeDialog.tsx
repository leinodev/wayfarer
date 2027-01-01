import { useState } from 'react'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/cn'

import { useBillingOn, useCheckout, type PaidPlan } from './api'

type Offer = { plan: PaidPlan; label: string; price: string; note: string }

/** Choose a plan, then pay on Stripe Checkout (which handles VAT and the withdrawal consent). */
export function UpgradeDialog({ open, onClose, reason }: { open: boolean; onClose: () => void; reason?: string }) {
  const billing = useBillingOn()
  const checkout = useCheckout()
  const [plan, setPlan] = useState<PaidPlan>('plus_yearly')

  const offers: Offer[] = billing
    ? [
        { plan: 'plus_monthly', label: 'Monthly', price: `${billing.prices.plus_monthly} a month`, note: 'Cancel any time.' },
        { plan: 'plus_yearly', label: 'Yearly', price: `${billing.prices.plus_yearly} a year`, note: 'Two months free.' },
        ...(billing.founder.available
          ? [
              {
                plan: 'founder_lifetime' as const,
                label: 'Founder',
                price: `${billing.prices.founder_lifetime} once`,
                note: `Plus for life. ${billing.founder.remaining} left.`,
              },
            ]
          : []),
      ]
    : []

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="Upgrade to Plus"
      description="No limits on goals, insight history or files."
    >
      <div className="flex flex-col gap-4">
        {reason && <p className="rounded-lg bg-surface-2 px-3 py-2 text-sm">{reason}</p>}
        {!billing ? (
          <Spinner />
        ) : (
          <fieldset className="flex flex-col gap-2">
            <legend className="sr-only">Plan</legend>
            {offers.map((offer) => (
              <label
                key={offer.plan}
                className={cn(
                  'flex min-h-11 cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm',
                  plan === offer.plan ? 'border-green-500/60 bg-green-900/40' : 'border-border bg-surface',
                )}
              >
                <input
                  type="radio"
                  name="plan"
                  className="mt-0.5 size-4 accent-green-500"
                  checked={plan === offer.plan}
                  onChange={() => setPlan(offer.plan)}
                />
                <span className="flex-1">
                  <span className="font-medium">{offer.label}</span> <span>{offer.price}</span>
                  <span className="block text-fg-muted">{offer.note}</span>
                </span>
              </label>
            ))}
          </fieldset>
        )}
        <FormError message={checkout.isError ? errorMessage(checkout.error) : null} />
        <p className="text-xs text-fg-faint">
          Prices include VAT where it applies. You pay on Stripe and can cancel from Settings.
        </p>
        <div className="flex justify-end gap-3">
          <Button variant="secondary" onClick={onClose}>
            Not now
          </Button>
          <Button loading={checkout.isPending} disabled={!billing} onClick={() => checkout.mutate(plan)}>
            Continue to payment
          </Button>
        </div>
      </div>
    </Dialog>
  )
}
