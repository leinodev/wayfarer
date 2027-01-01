import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'

import { useForgotPassword } from './api'
import { AuthLayout } from './AuthLayout'
import { TextLink } from './TextLink'

const schema = z.object({ email: z.email({ error: 'Enter a valid email' }) })
type Values = z.infer<typeof schema>

const footer = (
  <>
    Remembered it? <TextLink to="/login">Back to sign in</TextLink>
  </>
)

export function ForgotPasswordPage() {
  const forgot = useForgotPassword()
  const {
    register,
    handleSubmit,
    getValues,
    formState: { errors },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: '' } })

  if (forgot.isSuccess) {
    return (
      <AuthLayout title="Check your inbox" subtitle="A link is on its way." footer={footer}>
        <p className="text-sm text-fg-muted">
          If an account exists for {getValues('email')},
          we've sent a link to reset the password. It works for 1 hour.
        </p>
      </AuthLayout>
    )
  }

  return (
    <AuthLayout title="Reset your password" subtitle="We'll email you a link to choose a new one." footer={footer}>
      <form noValidate onSubmit={handleSubmit((values) => forgot.mutate(values))} className="flex flex-col gap-4">
        <FormError message={forgot.isError ? errorMessage(forgot.error) : null} />
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register('email')}
        />
        <Button type="submit" loading={forgot.isPending} className="mt-1">
          Send reset link
        </Button>
      </form>
    </AuthLayout>
  )
}
