import { createBrowserRouter, Navigate, type RouteObject } from 'react-router'

import { AppShell } from '@/components/layout/AppShell'
import { RedirectIfAuthed, RequireAuth } from '@/features/auth/RequireAuth'
import { TodayPage } from '@/features/today/TodayPage'
import { ModuleRoute } from '@/modules/ModuleRoute'
import { MODULE_REGISTRY } from '@/modules/registry'

export const routes: RouteObject[] = [
  {
    element: <RedirectIfAuthed />,
    children: [
      { path: '/login', lazy: async () => ({ Component: (await import('@/features/auth/LoginPage')).LoginPage }) },
      {
        path: '/register',
        lazy: async () => ({ Component: (await import('@/features/auth/RegisterPage')).RegisterPage }),
      },
      {
        path: '/forgot-password',
        lazy: async () => ({ Component: (await import('@/features/auth/ForgotPasswordPage')).ForgotPasswordPage }),
      },
    ],
  },
  {
    element: <RequireAuth />,
    children: [
      {
        path: '/welcome',
        lazy: async () => ({ Component: (await import('@/features/onboarding/WelcomePage')).WelcomePage }),
      },
      {
        element: <AppShell />,
        children: [
          { path: '/', element: <Navigate to="/today" replace /> },
          { path: '/today', element: <TodayPage /> },
          {
            // Home-screen shortcut and notification target: Today with the quick log open.
            path: '/log',
            lazy: async () => ({ Component: (await import('@/features/progress/LogRoute')).LogRoute }),
          },
          {
            path: '/goals',
            lazy: async () => ({ Component: (await import('@/features/goals/GoalsPage')).GoalsPage }),
          },
          {
            path: '/goals/:goalId',
            lazy: async () => ({
              Component: (await import('@/features/goals/GoalDetailPage')).GoalDetailPage,
            }),
          },
          {
            path: '/calendar',
            lazy: async () => ({ Component: (await import('@/features/calendar/CalendarPage')).CalendarPage }),
          },
          {
            path: '/graph',
            lazy: async () => ({ Component: (await import('@/features/graph/GraphPage')).GraphPage }),
          },
          {
            path: '/artefacts',
            lazy: async () => ({ Component: (await import('@/features/artefacts/ArtefactsPage')).ArtefactsPage }),
          },
          {
            path: '/artefacts/:artefactId',
            lazy: async () => ({ Component: (await import('@/features/artefacts/ArtefactPage')).ArtefactPage }),
          },
          {
            path: '/checkin',
            lazy: async () => ({ Component: (await import('@/features/checkins/CheckinPage')).CheckinPage }),
          },
          {
            path: '/insights',
            lazy: async () => ({ Component: (await import('@/features/insights/InsightsPage')).InsightsPage }),
          },
          {
            path: '/dashboard',
            lazy: async () => ({ Component: (await import('@/features/dashboard/DashboardPage')).DashboardPage }),
          },
          {
            path: '/settings',
            lazy: async () => ({ Component: (await import('@/features/settings/SettingsPage')).SettingsPage }),
          },
          ...Object.entries(MODULE_REGISTRY).map(([id, m]) => ({
            path: `${m.path}/*`,
            element: <ModuleRoute id={id} />,
          })),
        ],
      },
    ],
  },
  // Emailed links: public, so they work whether or not this browser is signed in.
  {
    path: '/signup',
    lazy: async () => ({ Component: (await import('@/features/auth/CompleteSignupPage')).CompleteSignupPage }),
  },
  {
    path: '/unsubscribe',
    lazy: async () => ({ Component: (await import('@/features/notifications/UnsubscribePage')).UnsubscribePage }),
  },
  {
    path: '/reset-password',
    lazy: async () => ({ Component: (await import('@/features/auth/ResetPasswordPage')).ResetPasswordPage }),
  },
  {
    path: '/verify-email',
    lazy: async () => ({ Component: (await import('@/features/auth/VerifyEmailPage')).VerifyEmailPage }),
  },
  {
    path: '/confirm-email',
    lazy: async () => ({ Component: (await import('@/features/auth/ConfirmEmailPage')).ConfirmEmailPage }),
  },
  {
    path: '/link-account',
    lazy: async () => ({ Component: (await import('@/features/auth/LinkAccountPage')).LinkAccountPage }),
  },
  {
    // Public, outside both auth groups: works signed in or out.
    path: '/licences',
    lazy: async () => ({ Component: (await import('@/features/legal/LicencesPage')).LicencesPage }),
  },
  {
    path: '/confirm-deletion',
    lazy: async () => ({ Component: (await import('@/features/auth/DeletionPages')).ConfirmDeletionPage }),
  },
  {
    path: '/cancel-deletion',
    lazy: async () => ({ Component: (await import('@/features/auth/DeletionPages')).CancelDeletionPage }),
  },
  {
    path: '/privacy',
    lazy: async () => ({ Component: (await import('@/features/legal/LegalPages')).PrivacyPage }),
  },
  {
    path: '/terms',
    lazy: async () => ({ Component: (await import('@/features/legal/LegalPages')).TermsPage }),
  },
  {
    path: '/legal',
    lazy: async () => ({ Component: (await import('@/features/legal/LegalPages')).LegalNoticePage }),
  },
  {
    path: '/subprocessors',
    lazy: async () => ({ Component: (await import('@/features/legal/LegalPages')).SubprocessorsPage }),
  },
  { path: '*', element: <Navigate to="/" replace /> },
]

export function createAppRouter() {
  return createBrowserRouter(routes)
}
