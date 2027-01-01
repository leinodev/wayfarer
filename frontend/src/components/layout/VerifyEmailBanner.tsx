import { MailWarning } from 'lucide-react'

import { errorMessage } from '@/api/client'
import { useMe, useResendVerification } from '@/features/auth/api'

/** Shown until the account's email is confirmed: unconfirmed addresses can't recover the account. */
export function VerifyEmailBanner() {
  const me = useMe()
  const resend = useResendVerification()
  if (!me.data || me.data.email_verified) return null
  return (
    <div
      role="status"
      aria-label="Confirm your email"
      className="mb-4 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-lg border border-amber-500/40 bg-amber-900 px-3 py-2 text-sm text-amber-300"
    >
      <MailWarning aria-hidden className="size-4 shrink-0" />
      <span className="flex-1">
        Please confirm your email address: we sent you a link. It lets you recover your account.
      </span>
      {resend.isSuccess ? (
        <span>Sent. Check your inbox.</span>
      ) : resend.isError ? (
        <span>{errorMessage(resend.error)}</span>
      ) : (
        <button
          type="button"
          disabled={resend.isPending}
          onClick={() => resend.mutate()}
          className="font-medium underline underline-offset-2 hover:text-amber-200"
        >
          Resend link
        </button>
      )}
    </div>
  )
}
