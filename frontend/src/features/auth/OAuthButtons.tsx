import { useMeta } from '@/features/legal/useMeta'

import { providerLabel } from './providers'

/** "Continue with Google/Apple" for the providers this server enables; nothing otherwise. */
export function OAuthButtons() {
  const providers = useMeta().data?.sign_in_providers ?? []
  if (providers.length === 0) return null
  return (
    <div className="flex flex-col gap-3">
      <div className="flex items-center gap-3 text-xs text-fg-faint" aria-hidden>
        <span className="h-px flex-1 bg-border" />
        or
        <span className="h-px flex-1 bg-border" />
      </div>
      {providers.map((id) => (
        <a
          key={id}
          href={`/api/auth/oauth/${id}/start`}
          className="flex h-10 items-center justify-center rounded-lg border border-border bg-surface-2 px-4 text-sm font-medium text-fg hover:bg-surface-3"
        >
          Continue with {providerLabel(id)}
        </a>
      ))}
    </div>
  )
}
