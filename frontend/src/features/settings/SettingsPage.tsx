import { useNavigate, useSearchParams } from 'react-router'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError } from '@/components/ui/Field'
import { FullPageSpinner } from '@/components/ui/Spinner'
import { useMe, useRevokeSessions } from '@/features/auth/api'
import { PlanSection } from '@/features/billing/PlanSection'
import { providerLabel } from '@/features/auth/providers'

import { ConnectedAccountsSection } from './ConnectedAccountsSection'
import { DataSection } from './DataSection'
import { DeleteAccountSection } from './DeleteAccountSection'
import { EmailSection } from './EmailSection'
import { NotificationsSection } from './NotificationsSection'
import { PasswordSection } from './PasswordSection'
import { ProfileSection } from './ProfileSection'
import { SettingsSection } from './SettingsSection'

const CONNECT_ERRORS: Record<string, string> = {
  already_linked: 'That Google or Apple account is connected to another Wayfarer account.',
  already_connected: 'You already have an account from that provider connected. Disconnect it first.',
  oauth: "Connecting didn't complete. Try again.",
}

/** The outcome of returning from Google or Apple (`?connected=google`, `?error=...`). */
function ConnectOutcome() {
  const [params] = useSearchParams()
  const connected = params.get('connected')
  const error = params.get('error')
  if (connected) {
    return (
      <p role="status" className="rounded-lg border border-green-500/40 bg-green-900 px-3 py-2 text-sm text-green-300">
        {providerLabel(connected)} connected.
      </p>
    )
  }
  return <FormError message={error ? (CONNECT_ERRORS[error] ?? CONNECT_ERRORS.oauth) : null} />
}

function SessionsSection() {
  const revoke = useRevokeSessions()
  const navigate = useNavigate()
  return (
    <SettingsSection
      title="Sessions"
      description="Signed in on a device you no longer use? Sign out everywhere, this device included."
    >
      <FormError message={revoke.isError ? errorMessage(revoke.error) : null} />
      <div>
        <Button
          variant="danger"
          loading={revoke.isPending}
          onClick={() => revoke.mutate(undefined, { onSuccess: () => navigate('/login', { replace: true }) })}
        >
          Sign out everywhere
        </Button>
      </div>
    </SettingsSection>
  )
}

export function SettingsPage() {
  const me = useMe()
  if (!me.data) return <FullPageSpinner />
  const user = me.data
  return (
    <section className="flex max-w-2xl flex-col gap-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>
        <p className="mt-1 text-sm text-fg-muted">Your profile, sign-in, sessions, notifications and data.</p>
      </header>
      <ConnectOutcome />
      <ProfileSection user={user} />
      <EmailSection user={user} />
      <PasswordSection user={user} />
      <ConnectedAccountsSection />
      <SessionsSection />
      <PlanSection />
      <NotificationsSection />
      <DataSection />
      <DeleteAccountSection user={user} />
    </section>
  )
}
