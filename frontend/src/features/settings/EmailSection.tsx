import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { errorMessage, fieldErrors } from '@/api/client'
import { Badge } from '@/components/ui/Badge'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'
import { useChangeEmail, useResendVerification, type User } from '@/features/auth/api'

import { Notice, SettingsSection } from './SettingsSection'

const schema = z.object({
  new_email: z.email({ error: 'Enter a valid email' }),
  password: z.string(),
})
type Values = z.infer<typeof schema>

export function EmailSection({ user }: { user: User }) {
  const change = useChangeEmail()
  const resend = useResendVerification()
  const {
    register,
    handleSubmit,
    setError,
    getValues,
    formState: { errors },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { new_email: '', password: '' } })

  const onSubmit = handleSubmit(({ new_email, password }) =>
    change.mutate(user.has_password ? { new_email, password } : { new_email }, {
      onError: (err) => {
        for (const [field, message] of Object.entries(fieldErrors(err))) {
          if (field === 'new_email' || field === 'password') setError(field, { message })
        }
      },
    }),
  )
  const handled = Object.keys(fieldErrors(change.error)).length > 0

  return (
    <SettingsSection title="Email" description="Where we send sign-in links and account notices.">
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-sm font-medium">{user.email}</span>
        {user.email_verified ? <Badge tone="good">Confirmed</Badge> : <Badge tone="warn">Not confirmed</Badge>}
        {!user.email_verified &&
          (resend.isSuccess ? (
            <Notice>Sent. Check your inbox.</Notice>
          ) : (
            <Button size="sm" variant="secondary" loading={resend.isPending} onClick={() => resend.mutate()}>
              Resend link
            </Button>
          ))}
      </div>
      {resend.isError && <FormError message={errorMessage(resend.error)} />}
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4 border-t border-border pt-4">
        <FormError message={change.isError && !handled ? errorMessage(change.error) : null} />
        <TextField
          label="New email"
          type="email"
          autoComplete="email"
          error={errors.new_email?.message}
          {...register('new_email')}
        />
        {user.has_password && (
          <TextField
            label="Password"
            type="password"
            autoComplete="current-password"
            error={errors.password?.message}
            {...register('password')}
          />
        )}
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" variant="secondary" loading={change.isPending}>
            Send confirmation link
          </Button>
          {change.isSuccess && (
            <Notice>Check {getValues('new_email')} for a link. Your email changes once you open it.</Notice>
          )}
        </div>
      </form>
    </SettingsSection>
  )
}
