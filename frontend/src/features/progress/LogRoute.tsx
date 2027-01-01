import { useNavigate, useSearchParams } from 'react-router'

import { TodayPage } from '@/features/today/TodayPage'

import { QuickLogDialog } from './QuickLogDialog'

/**
 * `/log?goal=ID`: Today with the quick log already open. The home-screen shortcut and
 * reminders link here, so logging is one tap away. Closing the dialog leaves you on Today.
 */
export function LogRoute() {
  const [params] = useSearchParams()
  const navigate = useNavigate()
  return (
    <>
      <TodayPage />
      <QuickLogDialog
        open
        defaultGoalId={params.get('goal') ?? undefined}
        onClose={() => navigate('/today', { replace: true })}
      />
    </>
  )
}
