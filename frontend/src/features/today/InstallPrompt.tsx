import { Smartphone } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useMe } from '@/features/auth/api'
import { isIosSafari, isStandalone, promptInstall, useInstallEvent } from '@/lib/pwa'

const DISMISSED_KEY = 'wayfarer.install-dismissed'
const DAY_MS = 24 * 60 * 60 * 1000
/** Ask only once someone has come back for a few days: by then logging is a habit worth an icon. */
const MIN_ACCOUNT_DAYS = 3

function wasDismissed(): boolean {
  try {
    return localStorage.getItem(DISMISSED_KEY) === '1'
  } catch {
    return false
  }
}

/** A card on Today offering to add Wayfarer to the home screen. */
export function InstallPrompt() {
  const me = useMe()
  const event = useInstallEvent()
  const [now] = useState(() => Date.now())
  const [dismissed, setDismissed] = useState(wasDismissed)

  const createdAt = me.data?.created_at
  const oldEnough = createdAt != null && now - Date.parse(createdAt) >= MIN_ACCOUNT_DAYS * DAY_MS
  const ios = !event && isIosSafari()
  if (!oldEnough || dismissed || isStandalone() || (!event && !ios)) return null

  const dismiss = () => {
    setDismissed(true)
    try {
      localStorage.setItem(DISMISSED_KEY, '1')
    } catch {
      // Private mode: it just asks again next time.
    }
  }

  return (
    <Card className="flex flex-wrap items-center gap-3 py-3">
      <Smartphone aria-hidden className="size-5 shrink-0 text-green-400" />
      <div className="min-w-0 flex-1">
        <p className="text-sm font-medium">Put Wayfarer on your home screen</p>
        <p className="text-xs text-fg-muted">
          {ios
            ? 'Tap Share, then Add to Home Screen. It opens like an app, straight to Today.'
            : 'It opens like an app, straight to Today, with shortcuts to log and check in.'}
        </p>
      </div>
      <div className="flex gap-2">
        <Button variant="ghost" size="sm" onClick={dismiss}>
          Not now
        </Button>
        {!ios && (
          <Button size="sm" onClick={() => void promptInstall()}>
            Install
          </Button>
        )}
      </div>
    </Card>
  )
}
