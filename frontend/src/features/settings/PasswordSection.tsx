import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'
import { useChangePassword, type User } from '@/features/auth/api'
import { passwordSchema } from '@/features/auth/passwordSchema'

import { Notice, SettingsSection } from './SettingsSection'

const schema = z.object({ current_password: z.string(), new_password: passwordSchema })
type Values = z.infer<typeof schema>

export function PasswordSection({ user }: { user: User }) {
  const change = useChangePassword()
  const hadPassword = user.has_password
  // Kept from the moment of saving: setting a first password flips has_password right after.
  const [saved, setSaved] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { current_password: '', new_password: '' } })

  const onSubmit = handleSubmit(({ current_password, new_password }) =>
    change.mutate(hadPassword ? { current_password, new_password } : { new_password }, {
      onSuccess: () => {
        reset()
        setSaved(
          hadPassword
            ? 'Password changed. Your other sessions were signed out.'
            : 'Password saved. You can now sign in with your email.',
        )
      },
      onError: (err) => {
        for (const [field, message] of Object.entries(fieldErrors(err))) {
          if (field === 'current_password' || field === 'new_password') setError(field, { message })
        }
      },
    }),
  )
  const handled = Object.keys(fieldErrors(change.error)).length > 0

  return (
    <SettingsSection
      title="Password"
      description={
        hadPassword
          ? 'Changing it signs you out on your other devices.'
          : 'You sign in with Google or Apple. Add a password to sign in with your email too.'
      }
    >
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormError message={change.isError && !handled ? errorMessage(change.error) : null} />
        {hadPassword && (
          <TextField
            label="Current password"
            type="password"
            autoComplete="current-password"
            error={errors.current_password?.message}
            {...register('current_password')}
          />
        )}
        <TextField
          label="New password"
          type="password"
          autoComplete="new-password"
          hint="At least 10 characters."
          error={errors.new_password?.message}
          {...register('new_password')}
        />
        <div className="flex flex-wrap items-center gap-3">
          <Button type="submit" variant="secondary" loading={change.isPending}>
            {hadPassword ? 'Change password' : 'Set password'}
          </Button>
          {change.isSuccess && saved && <Notice>{saved}</Notice>}
        </div>
      </form>
    </SettingsSection>
  )
}
