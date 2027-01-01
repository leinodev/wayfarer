import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'

import { useResetPassword } from './api'
import { AuthLayout } from './AuthLayout'
import { passwordSchema } from './passwordSchema'
import { INCOMPLETE_LINK, linkProblem } from './linkProblem'
import { TextLink } from './TextLink'
import { useLinkToken } from './useLinkToken'

const schema = z.object({ password: passwordSchema })
type Values = z.infer<typeof schema>

const footer = (
  <>
    Link not working? <TextLink to="/forgot-password">Send a new link</TextLink>
  </>
)

export function ResetPasswordPage() {
  const token = useLinkToken()
  const reset = useResetPassword()
  const navigate = useNavigate()
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { password: '' } })

  const onSubmit = handleSubmit(({ password }) => {
    if (!token) return
    reset.mutate(
      { token, password },
      {
        onSuccess: () => navigate('/today', { replace: true }),
        onError: (err) => {
          const message = fieldErrors(err).password
          if (message) setError('password', { message })
        },
      },
    )
  })

  const failed = reset.isError && !fieldErrors(reset.error).password

  return (
    <AuthLayout
      title="Choose a new password"
      subtitle="Setting it signs you out on every other device."
      footer={footer}
    >
      {!token ? (
        <p className="text-sm text-fg-muted">{INCOMPLETE_LINK}</p>
      ) : (
        <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
          <FormError message={failed ? linkProblem(reset.error) : null} />
          <TextField
            label="New password"
            type="password"
            autoComplete="new-password"
            hint="At least 10 characters."
            error={errors.password?.message}
            {...register('password')}
          />
          <Button type="submit" loading={reset.isPending} className="mt-1">
            Set password
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
