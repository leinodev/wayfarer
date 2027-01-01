import { WifiOff } from 'lucide-react'
import { useSyncExternalStore } from 'react'

function subscribe(onChange: () => void) {
  window.addEventListener('online', onChange)
  window.addEventListener('offline', onChange)
  return () => {
    window.removeEventListener('online', onChange)
    window.removeEventListener('offline', onChange)
  }
}

/** The app shell still opens offline (service worker); this says why nothing saves. */
export function OfflineBanner() {
  const online = useSyncExternalStore(subscribe, () => navigator.onLine, () => true)
  if (online) return null
  return (
    <p
      role="status"
      className="mb-4 flex items-center gap-2 rounded-[10px] border border-amber-500/40 bg-amber-950/40 px-4 py-3 text-sm text-amber-200"
    >
      <WifiOff aria-hidden className="size-4 shrink-0" />
      You're offline. Changes won't save until you're back online.
    </p>
  )
}
