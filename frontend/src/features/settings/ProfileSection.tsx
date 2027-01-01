import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { z } from 'zod'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'
import { useUpdateMe, type User } from '@/features/auth/api'

import { Notice, SettingsSection } from './SettingsSection'

const schema = z.object({
  display_name: z.string().trim().min(1, { error: 'Tell us what to call you' }).max(80),
  timezone: z.string().min(1, { error: 'Choose your timezone' }),
})
type Values = z.infer<typeof schema>

const TIMEZONES = Intl.supportedValuesOf?.('timeZone') ?? []

export function ProfileSection({ user }: { user: User }) {
  const update = useUpdateMe()
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { display_name: user.display_name, timezone: user.timezone },
  })

  return (
    <SettingsSection title="Profile">
      <form noValidate onSubmit={handleSubmit((v) => update.mutate(v))} className="flex flex-col gap-4">
        <FormError message={update.isError ? errorMessage(update.error) : null} />
        <TextField label="Name" autoComplete="name" error={errors.display_name?.message} {...register('display_name')} />
        <TextField
          label="Timezone"
          list="settings-timezones"
          hint="Used to decide when your day starts and ends."
          error={errors.timezone?.message}
          {...register('timezone')}
        />
        <datalist id="settings-timezones">
          {TIMEZONES.map((tz) => (
            <option key={tz} value={tz} />
          ))}
        </datalist>
        <div className="flex items-center gap-3">
          <Button type="submit" loading={update.isPending}>
            Save profile
          </Button>
          {update.isSuccess && <Notice>Saved</Notice>}
        </div>
      </form>
    </SettingsSection>
  )
}
