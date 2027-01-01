import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'

import { useLinkAccount, useLinkInfo } from './api'
import { AuthLayout } from './AuthLayout'
import { INCOMPLETE_LINK, linkProblem } from './linkProblem'
import { providerLabel } from './providers'
import { TextLink } from './TextLink'
import { useLinkToken } from './useLinkToken'

const schema = z.object({ password: z.string().min(1, { error: 'Enter your password' }) })
type Values = z.infer<typeof schema>

const footer = (
  <>
    Not you? <TextLink to="/login">Sign in</TextLink>
  </>
)

export function LinkAccountPage() {
  const token = useLinkToken()
  const info = useLinkInfo(token)
  const link = useLinkAccount()
  const navigate = useNavigate()
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { password: '' } })

  const provider = info.data ? providerLabel(info.data.provider) : 'your account'
  const onSubmit = handleSubmit(({ password }) => {
    if (!token) return
    link.mutate({ token, password }, { onSuccess: () => navigate('/today', { replace: true }) })
  })

  let body
  if (!token) body = <p className="text-sm text-fg-muted">{INCOMPLETE_LINK}</p>
  else if (info.isPending) body = <Spinner />
  else if (info.isError)
    body = (
      <p role="alert" className="text-sm text-red-300">
        {linkProblem(info.error)}
      </p>
    )
  else if (!info.data.has_password)
    body = (
      <p className="text-sm text-fg-muted">
        {info.data.email} already has a Wayfarer account
        without a password. Sign in the way you usually do, then connect {provider} in Settings.
      </p>
    )
  else
    body = (
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <p className="text-sm text-fg-muted">
          {info.data.email} already has a Wayfarer
          account. Enter its password to connect {provider} and sign in.
        </p>
        <FormError message={link.isError ? errorMessage(link.error) : null} />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          error={errors.password?.message}
          {...register('password')}
        />
        <Button type="submit" loading={link.isPending} className="mt-1">
          Connect and sign in
        </Button>
      </form>
    )

  return (
    <AuthLayout title={`Connect ${provider}`} subtitle="We never connect accounts without your password." footer={footer}>
      {body}
    </AuthLayout>
  )
}
