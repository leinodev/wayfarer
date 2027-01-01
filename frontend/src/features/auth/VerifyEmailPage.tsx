import { useCallback } from 'react'

import { Spinner } from '@/components/ui/Spinner'

import { useVerifyEmail } from './api'
import { AuthLayout } from './AuthLayout'
import { INCOMPLETE_LINK, linkProblem } from './linkProblem'
import { TextLink } from './TextLink'
import { useLinkToken } from './useLinkToken'
import { useOncePerKey } from './useOnce'

export function VerifyEmailPage() {
  const token = useLinkToken()
  const verify = useVerifyEmail()
  const { mutate } = verify
  useOncePerKey(
    token,
    useCallback((t: string) => mutate({ token: t }), [mutate]),
  )

  const footer = <TextLink to="/today">Continue</TextLink>
  if (verify.isSuccess) {
    return (
      <AuthLayout title="Email confirmed" subtitle="Thanks: you can always recover your account now." footer={footer}>
        <p className="text-sm text-fg-muted">Your email address is confirmed.</p>
      </AuthLayout>
    )
  }
  return (
    <AuthLayout title="Confirm your email" subtitle="Checking your link." footer={footer}>
      {!token ? (
        <p className="text-sm text-fg-muted">{INCOMPLETE_LINK}</p>
      ) : verify.isError ? (
        <p role="alert" className="text-sm text-red-300">
          {linkProblem(verify.error)} You can send a new one from Settings.
        </p>
      ) : (
        <p className="flex items-center gap-2 text-sm text-fg-muted">
          <Spinner /> Confirming…
        </p>
      )}
    </AuthLayout>
  )
}
