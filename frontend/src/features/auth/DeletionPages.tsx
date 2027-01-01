import { useCallback } from 'react'

import { Spinner } from '@/components/ui/Spinner'
import { formatDay } from '@/lib/dates'

import { useCancelDeletionLink, useConfirmDeletion } from './api'
import { AuthLayout } from './AuthLayout'
import { INCOMPLETE_LINK, linkProblem } from './linkProblem'
import { TextLink } from './TextLink'
import { useLinkToken } from './useLinkToken'
import { useOncePerKey } from './useOnce'

function Pending({ token, error, label }: { token: string | null; error: unknown; label: string }) {
  if (!token) return <p className="text-sm text-fg-muted">{INCOMPLETE_LINK}</p>
  if (error) {
    return (
      <p role="alert" className="text-sm text-red-300">
        {linkProblem(error)}
      </p>
    )
  }
  return (
    <p className="flex items-center gap-2 text-sm text-fg-muted">
      <Spinner /> {label}
    </p>
  )
}

/** The emailed link of accounts without a password: starts the grace period. */
export function ConfirmDeletionPage() {
  const token = useLinkToken()
  const confirm = useConfirmDeletion()
  const { mutate } = confirm
  useOncePerKey(
    token,
    useCallback((t: string) => mutate({ token: t }), [mutate]),
  )
  const footer = <TextLink to="/login">Sign in</TextLink>

  if (confirm.isSuccess) {
    const when = confirm.data.purge_after
    return (
      <AuthLayout title="Account deletion scheduled" subtitle="You have been signed out everywhere." footer={footer}>
        <p className="text-sm text-fg-muted">
          Your account will be deleted on {when ? formatDay(when) : 'the date in our email'}. We
          emailed you a link to cancel; signing in also lets you cancel from Settings.
        </p>
      </AuthLayout>
    )
  }
  return (
    <AuthLayout title="Delete your account" subtitle="Checking your link." footer={footer}>
      <Pending token={token} error={confirm.isError ? confirm.error : null} label="Confirming…" />
    </AuthLayout>
  )
}

/** The link in the "your account will be deleted" email. */
export function CancelDeletionPage() {
  const token = useLinkToken()
  const cancel = useCancelDeletionLink()
  const { mutate } = cancel
  useOncePerKey(
    token,
    useCallback((t: string) => mutate({ token: t }), [mutate]),
  )
  const footer = <TextLink to="/login">Sign in</TextLink>

  if (cancel.isSuccess) {
    return (
      <AuthLayout title="Your account will not be deleted" subtitle="Everything stays as it was." footer={footer}>
        <p className="text-sm text-fg-muted">Sign in to carry on where you left off.</p>
      </AuthLayout>
    )
  }
  return (
    <AuthLayout title="Keep your account" subtitle="Checking your link." footer={footer}>
      <Pending token={token} error={cancel.isError ? cancel.error : null} label="Cancelling the deletion…" />
    </AuthLayout>
  )
}
