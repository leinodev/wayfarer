import { useCallback } from 'react'

import { Spinner } from '@/components/ui/Spinner'

import { useConfirmEmail } from './api'
import { AuthLayout } from './AuthLayout'
import { INCOMPLETE_LINK, linkProblem } from './linkProblem'
import { TextLink } from './TextLink'
import { useLinkToken } from './useLinkToken'
import { useOncePerKey } from './useOnce'

export function ConfirmEmailPage() {
  const token = useLinkToken()
  const confirm = useConfirmEmail()
  const { mutate } = confirm
  useOncePerKey(
    token,
    useCallback((t: string) => mutate({ token: t }), [mutate]),
  )

  const footer = <TextLink to="/today">Continue</TextLink>
  if (confirm.isSuccess) {
    return (
      <AuthLayout title="Email changed" subtitle="Other devices were signed out." footer={footer}>
        <p className="text-sm text-fg-muted">
          Your email is now {confirm.data.email}.
        </p>
      </AuthLayout>
    )
  }
  return (
    <AuthLayout title="Confirm your new email" subtitle="Checking your link." footer={footer}>
      {!token ? (
        <p className="text-sm text-fg-muted">{INCOMPLETE_LINK}</p>
      ) : confirm.isError ? (
        <p role="alert" className="text-sm text-red-300">
          {linkProblem(confirm.error)} You can ask for a new one in Settings.
        </p>
      ) : (
        <p className="flex items-center gap-2 text-sm text-fg-muted">
          <Spinner /> Confirming…
        </p>
      )}
    </AuthLayout>
  )
}
