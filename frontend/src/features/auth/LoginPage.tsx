import { zodResolver } from '@hookform/resolvers/zod'
import { useForm } from 'react-hook-form'
import { Link, useLocation, useNavigate, useSearchParams } from 'react-router'
import { z } from 'zod'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'

import { useLogin } from './api'
import { AuthLayout } from './AuthLayout'
import { OAuthButtons } from './OAuthButtons'

const schema = z.object({
  email: z.email({ error: 'Enter a valid email' }),
  password: z.string().min(1, { error: 'Enter your password' }),
})
type Values = z.infer<typeof schema>

export function LoginPage() {
  const login = useLogin()
  const navigate = useNavigate()
  const from = (useLocation().state as { from?: string } | null)?.from ?? '/today'
  const [params] = useSearchParams()
  const oauthFailed = params.get('error') === 'oauth'
  const inviteRequired = params.get('error') === 'invite_required'
  const deletionScheduled = params.get('deletion') === 'scheduled'
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: '', password: '' } })

  const onSubmit = handleSubmit((values) =>
    login.mutate(values, { onSuccess: () => navigate(from, { replace: true }) }),
  )

  return (
    <AuthLayout
      title="Welcome back"
      subtitle="Pick up where you left off."
      footer={
        <>
          New here?{' '}
          <Link to="/register" className="font-medium text-green-400 hover:text-green-300">
            Create an account
          </Link>
        </>
      }
    >
      <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
        {deletionScheduled && (
          <p
            role="status"
            className="rounded-lg border border-amber-500/40 bg-amber-900 px-3 py-2 text-sm text-amber-300"
          >
            Your account will be deleted in 7 days. We emailed you a link to cancel. Changed your
            mind? Sign in and cancel from the banner.
          </p>
        )}
        <FormError
          message={
            login.isError
              ? errorMessage(login.error)
              : oauthFailed
                ? "Signing in with Google or Apple didn't complete. Try again, or use your email and password."
                : inviteRequired
                  ? 'Wayfarer is in closed beta: new accounts need an invite code. Create your account with the code first, then connect Google or Apple in Settings.'
                  : null
          }
        />
        <TextField
          label="Email"
          type="email"
          autoComplete="email"
          error={errors.email?.message}
          {...register('email')}
        />
        <TextField
          label="Password"
          type="password"
          autoComplete="current-password"
          error={errors.password?.message}
          {...register('password')}
        />
        <Link
          to="/forgot-password"
          className="-mt-2 self-end text-xs font-medium text-green-400 hover:text-green-300"
        >
          Forgot password?
        </Link>
        <Button type="submit" loading={login.isPending} className="mt-1">
          Sign in
        </Button>
      </form>
      <div className="mt-4">
        <OAuthButtons />
      </div>
    </AuthLayout>
  )
}
