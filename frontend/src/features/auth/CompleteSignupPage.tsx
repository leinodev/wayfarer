import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { useNavigate } from 'react-router'
import { z } from 'zod'

import { fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'

import { useCompleteSignup } from './api'
import { AuthLayout } from './AuthLayout'
import { passwordSchema } from './passwordSchema'
import { INCOMPLETE_LINK, linkProblem } from './linkProblem'
import { TextLink } from './TextLink'
import { useLinkToken } from './useLinkToken'

const schema = z.object({ password: passwordSchema })
type Values = z.infer<typeof schema>

export function CompleteSignupPage() {
  const token = useLinkToken()
  const complete = useCompleteSignup()
  const navigate = useNavigate()
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { password: '' } })

  const onSubmit = handleSubmit(({ password }) => {
    if (!token) return
    complete.mutate(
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

  const failed = complete.isError && !fieldErrors(complete.error).password
  const footer = (
    <>
      Link not working? <TextLink to="/register">Start again</TextLink>
    </>
  )

  return (
    <AuthLayout title="Choose a password" subtitle="One last step to create your Wayfarer account." footer={footer}>
      {!token ? (
        <p className="text-sm text-fg-muted">{INCOMPLETE_LINK}</p>
      ) : (
        <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
          <FormError message={failed ? linkProblem(complete.error) : null} />
          <TextField
            label="Password"
            type="password"
            autoComplete="new-password"
            hint="At least 10 characters."
            error={errors.password?.message}
            {...register('password')}
          />
          <Button type="submit" loading={complete.isPending} className="mt-1">
            Create account
          </Button>
        </form>
      )}
    </AuthLayout>
  )
}
