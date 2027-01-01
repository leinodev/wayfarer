import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link } from 'react-router'
import { z } from 'zod'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'
import { useMeta } from '@/features/legal/useMeta'
import { browserTimezone } from '@/lib/dates'

import { useRegister } from './api'
import { AuthLayout } from './AuthLayout'
import { OAuthButtons } from './OAuthButtons'
import { TextLink } from './TextLink'

const schema = z.object({
  display_name: z.string().trim().min(1, { error: 'Tell us what to call you' }).max(80),
  email: z.email({ error: 'Enter a valid email' }),
  timezone: z.string().min(1, { error: 'Choose your timezone' }),
  invite_code: z.string().trim().max(64).optional(),
})
type Values = z.infer<typeof schema>
const FIELDS = Object.keys(schema.shape) as (keyof Values)[]

const TIMEZONES = Intl.supportedValuesOf?.('timeZone') ?? []

const signInFooter = (
  <>
    Already have an account? <TextLink to="/login">Sign in</TextLink>
  </>
)

export function RegisterPage() {
  const registerUser = useRegister()
  const inviteOnly = useMeta().data?.invite_only ?? false
  const {
    register,
    handleSubmit,
    setError,
    getValues,
    formState: { errors },
  } = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { display_name: '', email: '', timezone: browserTimezone() },
  })

  const onSubmit = handleSubmit(({ invite_code, ...values }) => {
    if (inviteOnly && !invite_code) {
      setError('invite_code', { message: 'Enter your invite code' })
      return
    }
    registerUser.mutate(inviteOnly ? { ...values, invite_code } : values, {
      onError: (err) => {
        for (const [field, message] of Object.entries(fieldErrors(err))) {
          if ((FIELDS as string[]).includes(field)) setError(field as keyof Values, { message })
        }
      },
    })
  })

  if (registerUser.isSuccess) {
    return (
      <AuthLayout
        title="Check your inbox"
        subtitle="One more step to create your account."
        footer={signInFooter}
      >
        <p className="text-sm text-fg-muted">
          We've sent a link to {getValues('email')}.
          Open it within 24 hours to choose a password and start using Wayfarer.
        </p>
        <p className="mt-3 text-sm text-fg-muted">
          No email after a few minutes? Check your spam folder, or{' '}
          <button
            type="button"
            onClick={() => registerUser.reset()}
            className="font-medium text-green-400 hover:text-green-300"
          >
            try again
          </button>
          .
        </p>
      </AuthLayout>
    )
  }

  const handled = Object.keys(fieldErrors(registerUser.error)).length > 0

  return (
    <AuthLayout
      title="Start your journey"
      subtitle="Set goals, log progress, and see what really moves you forward."
      footer={signInFooter}
    >
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        <FormError
          message={registerUser.isError && !handled ? errorMessage(registerUser.error) : null}
        />
        {inviteOnly && (
          <TextField
            label="Invite code"
            autoComplete="off"
            autoCapitalize="characters"
            spellCheck={false}
            hint="Wayfarer is in closed beta. Your code came with your invitation."
            error={errors.invite_code?.message}
            {...register('invite_code')}
          />
        )}
        <TextField
          label="Your name"
          autoComplete="name"
          error={errors.display_name?.message}
          {...register('display_name')}
        />
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          hint="We'll send a link to confirm it's yours."
          error={errors.email?.message}
          {...register('email')}
        />
        <TextField
          label="Timezone"
          list="timezones"
          hint="Used to decide when your day starts and ends."
          error={errors.timezone?.message}
          {...register('timezone')}
        />
        <datalist id="timezones">
          {TIMEZONES.map((tz) => (
            <option key={tz} value={tz} />
          ))}
        </datalist>
        <p className="text-xs text-fg-muted">
          By creating an account you agree to the{' '}
          <Link to="/terms" className="text-green-400 underline underline-offset-2 hover:text-green-300">
            Terms of service
          </Link>{' '}
          and confirm you have read the{' '}
          <Link to="/privacy" className="text-green-400 underline underline-offset-2 hover:text-green-300">
            Privacy policy
          </Link>
          .
        </p>
        <Button type="submit" loading={registerUser.isPending} className="mt-1">
          Create account
        </Button>
      </form>
      <div className="mt-4">
        <OAuthButtons />
      </div>
    </AuthLayout>
  )
}
