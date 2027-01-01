import '@fontsource-variable/inter'
import '@fontsource/jetbrains-mono/400.css'
import '@fontsource/jetbrains-mono/500.css'
import './styles/theme.css'

import { reactErrorHandler } from '@sentry/react'
import { QueryClientProvider } from '@tanstack/react-query'
import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router/dom'

import { api, type Schemas } from './api/client'
import { createQueryClient } from './api/queryClient'
import { unauthorizedHandler } from './api/unauthorized'
import { configureAnalytics } from './lib/analytics'
import { initMonitoring } from './lib/monitoring'
import { listenForInstallPrompt } from './lib/pwa'
import { createAppRouter } from './router'

initMonitoring()
// Chrome offers installing soon after load; keep the offer for the card on Today.
listenForInstallPrompt()

const router = createAppRouter()
const queryClient = createQueryClient({ onUnauthorized: () => onUnauthorized() })
const onUnauthorized = unauthorizedHandler(queryClient, router)
// Funnel analytics only where the operator set up their own Umami (see /api/meta).
queryClient
  .fetchQuery({ queryKey: ['meta'], queryFn: () => api<Schemas['MetaOut']>('/meta'), staleTime: Infinity })
  .then((meta) => configureAnalytics(meta.analytics))
  .catch(() => undefined)

// Errors caught by React Router's boundary reach onCaughtError; without a DSN these are no-ops.
createRoot(document.getElementById('root')!, {
  onCaughtError: reactErrorHandler(),
  onUncaughtError: reactErrorHandler(),
}).render(
  <StrictMode>
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={router} />
    </QueryClientProvider>
  </StrictMode>,
)
