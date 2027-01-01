import { useEffect, useState } from 'react'

import { PLAN_LIMIT_EVENT } from '@/api/client'

import { UpgradeDialog } from './UpgradeDialog'

/** Mounted once in the app shell: any request over a Free limit opens the upgrade prompt. */
export function PlanLimitDialog() {
  const [reason, setReason] = useState<string | null>(null)
  useEffect(() => {
    const onLimit = (event: Event) => setReason((event as CustomEvent<{ message: string }>).detail.message)
    window.addEventListener(PLAN_LIMIT_EVENT, onLimit)
    return () => window.removeEventListener(PLAN_LIMIT_EVENT, onLimit)
  }, [])
  return <UpgradeDialog open={reason !== null} onClose={() => setReason(null)} reason={reason ?? undefined} />
}
