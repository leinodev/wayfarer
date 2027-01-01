import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { useIdentities, useUnlinkIdentity } from '@/features/auth/api'
import { providerLabel } from '@/features/auth/providers'
import { useMeta } from '@/features/legal/useMeta'

import { SettingsSection } from './SettingsSection'

export function ConnectedAccountsSection() {
  const enabled = useMeta().data?.sign_in_providers ?? []
  const identities = useIdentities()
  const unlink = useUnlinkIdentity()

  const linked = identities.data ?? []
  // Providers this server offers, plus any connected earlier and since switched off.
  const shown = [...new Set([...enabled, ...linked.map((i) => i.provider)])]

  let body
  if (identities.isPending) body = <Spinner />
  else if (identities.isError) body = <FormError message={errorMessage(identities.error)} />
  else if (shown.length === 0)
    body = <p className="text-sm text-fg-muted">Google and Apple sign-in are not available on this server.</p>
  else
    body = (
      <ul className="flex flex-col divide-y divide-border">
        {shown.map((provider) => {
          const identity = linked.find((i) => i.provider === provider)
          const label = providerLabel(provider)
          return (
            <li key={provider} className="flex flex-wrap items-center justify-between gap-3 py-3 first:pt-0 last:pb-0">
              <div>
                <p className="text-sm font-medium">{label}</p>
                <p className="text-xs text-fg-muted">
                  {identity ? (identity.email ? `Connected as ${identity.email}` : 'Connected') : 'Not connected'}
                </p>
              </div>
              {identity ? (
                <Button
                  size="sm"
                  variant="ghost"
                  loading={unlink.isPending && unlink.variables === provider}
                  onClick={() => unlink.mutate(provider)}
                >
                  Disconnect {label}
                </Button>
              ) : enabled.includes(provider) ? (
                <a
                  href={`/api/auth/oauth/${provider}/start?intent=connect`}
                  className="inline-flex h-8 items-center rounded-lg border border-border bg-surface-2 px-3 text-sm text-fg hover:bg-surface-3"
                >
                  Connect {label}
                </a>
              ) : null}
            </li>
          )
        })}
      </ul>
    )

  return (
    <SettingsSection title="Connected accounts" description="Sign in with Google or Apple instead of a password.">
      <FormError message={unlink.isError ? errorMessage(unlink.error) : null} />
      {body}
    </SettingsSection>
  )
}
