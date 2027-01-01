import { CloudOff, WifiOff } from 'lucide-react'
import { Navigate, Outlet, useLocation } from 'react-router'

import { ApiError } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/EmptyState'
import { FullPageSpinner } from '@/components/ui/Spinner'

import { useMe } from './api'

function isSignedOut(error: unknown) {
  return error instanceof ApiError && error.status === 401
}

export function RequireAuth() {
  const me = useMe()
  const location = useLocation()
  if (me.isPending) return <FullPageSpinner />
  if (me.isError && isSignedOut(me.error)) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  if (me.isError) {
    // The service worker opens the app shell without a connection; say so plainly.
    const offline = !navigator.onLine
    return (
      <main className="grid min-h-dvh place-items-center bg-bg px-4">
        <EmptyState
          icon={offline ? WifiOff : CloudOff}
          title={offline ? "You're offline" : "Can't reach Wayfarer"}
          description={
            offline
              ? 'Wayfarer needs a connection to load your goals. It opens as soon as you are back online.'
              : "The server didn't respond. Check that the API is running, then try again."
          }
          action={<Button onClick={() => me.refetch()}>Try again</Button>}
        />
      </main>
    )
  }
  // New accounts go through the welcome flow once (finished or skipped).
  if (me.data && !me.data.onboarded && location.pathname !== '/welcome') {
    return <Navigate to="/welcome" replace />
  }
  return <Outlet />
}

/** For /login and /register: signed-in users go straight to the app. */
export function RedirectIfAuthed() {
  const me = useMe()
  if (me.isPending) return <FullPageSpinner />
  if (me.data) return <Navigate to="/today" replace />
  return <Outlet />
}
