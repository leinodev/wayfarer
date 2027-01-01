import { Plus } from 'lucide-react'
import { useState } from 'react'
import { Outlet, useMatch, useNavigate } from 'react-router'

import { Button } from '@/components/ui/Button'

import { useLogout, useMe } from '@/features/auth/api'
import { PlanLimitDialog } from '@/features/billing/PlanLimitDialog'
import { QuickLogDialog } from '@/features/progress/QuickLogDialog'

import { BottomNav, Sidebar } from './Sidebar'
import { DeletionBanner } from './DeletionBanner'
import { OfflineBanner } from './OfflineBanner'
import { VerifyEmailBanner } from './VerifyEmailBanner'

export function AppShell() {
  const me = useMe()
  const logout = useLogout()
  const navigate = useNavigate()
  const [logging, setLogging] = useState(false)
  const viewedGoal = useMatch('/goals/:goalId')?.params.goalId

  const signOut = () =>
    logout.mutate(undefined, { onSettled: () => navigate('/login', { replace: true }) })

  return (
    <div className="flex min-h-dvh bg-bg">
      <Sidebar
        displayName={me.data?.display_name}
        onSignOut={signOut}
        signingOut={logout.isPending}
      />
      <main className="min-w-0 flex-1 px-4 pt-6 pb-24 md:px-10 md:pt-10 md:pb-10">
        <div className="mx-auto max-w-5xl">
          <OfflineBanner />
          <DeletionBanner />
          <VerifyEmailBanner />
          <div className="mb-4 flex justify-end">
            <Button size="sm" variant="secondary" onClick={() => setLogging(true)}>
              <Plus aria-hidden className="size-4" />
              Log progress
            </Button>
          </div>
          <Outlet />
        </div>
        <QuickLogDialog open={logging} onClose={() => setLogging(false)} defaultGoalId={viewedGoal} />
        <PlanLimitDialog />
      </main>
      <BottomNav onSignOut={signOut} signingOut={logout.isPending} />
    </div>
  )
}
