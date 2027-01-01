import path from 'node:path'

import { defineConfig, devices } from '@playwright/test'

// Ports can be moved (E2E_API_PORT, E2E_WEB_PORT) to run beside a dev server that is already up.
const apiPort = process.env.E2E_API_PORT ?? '8000'
const webPort = process.env.E2E_WEB_PORT ?? '5173'
const oidcPort = process.env.E2E_OIDC_PORT ?? '8790'
const webUrl = `http://localhost:${webPort}`
const oidc = `http://localhost:${oidcPort}`

// The API and the job worker share these: emails go to backend/.outbox as JSON (the specs read
// them), links point at the web server, and "Sign in with Google" goes to e2e/support/fake-oidc.
const backendEnv = [
  'EMAIL_BACKEND=file',
  `EMAIL_OUTBOX_DIR=${path.resolve(import.meta.dirname, '../backend/.outbox')}`,
  `PUBLIC_BASE_URL=${webUrl}`,
  'EMAIL_REQUESTS_PER_IP=100000',
  'GOOGLE_CLIENT_ID=e2e-client',
  'GOOGLE_CLIENT_SECRET=e2e-secret',
  `GOOGLE_AUTHORIZE_URL=${oidc}/authorize`,
  `GOOGLE_TOKEN_URL=${oidc}/token`,
  `GOOGLE_JWKS_URL=${oidc}/jwks`,
  `GOOGLE_ISSUER=${oidc}`,
  // Web push on, written to backend/.outbox/push (the browser's subscription is stubbed).
  'PUSH_BACKEND=file',
  'VAPID_PUBLIC_KEY=e2e-public-key',
  'VAPID_PRIVATE_KEY=e2e-private-key',
].join(' ')

// Runs against the real API (needs Postgres: `make db-up && make migrate`) and the Vite dev server.
export default defineConfig({
  testDir: './e2e',
  fullyParallel: true,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL: webUrl,
    trace: 'retain-on-failure',
    actionTimeout: 10_000,
  },
  // Desktop runs every journey; the phones run the mobile ones (mobile.spec.ts). The PWA
  // spec needs a production build and has its own config (playwright.pwa.config.ts).
  testIgnore: /(pwa|billing|beta|site)\.spec\.ts/,
  projects: [
    { name: 'chromium', use: { ...devices['Desktop Chrome'] }, testIgnore: /(mobile|pwa|billing|beta|site)\.spec\.ts/ },
    { name: 'pixel-7', use: { ...devices['Pixel 7'] }, testMatch: /mobile\.spec\.ts/ },
    { name: 'iphone-14', use: { ...devices['iPhone 14'] }, testMatch: /mobile\.spec\.ts/ },
  ],
  webServer: [
    {
      command: `FAKE_OIDC_PORT=${oidcPort} node e2e/support/fake-oidc.mjs`,
      url: `${oidc}/health`,
      reuseExistingServer: !process.env.CI,
    },
    {
      command: `cd ../backend && ${backendEnv} uv run uvicorn app.main:app --port ${apiPort}`,
      url: `http://localhost:${apiPort}/api/health`,
      reuseExistingServer: !process.env.CI,
    },
    {
      // Sends the queued emails. Its own process, like production.
      command: `cd ../backend && ${backendEnv} JOB_POLL_SECONDS=0.2 uv run python -m app.jobs worker`,
      wait: { stdout: /worker_started/ },
    },
    {
      command: `API_PROXY_TARGET=http://localhost:${apiPort} pnpm dev --port ${webPort} --strictPort`,
      url: webUrl,
      reuseExistingServer: !process.env.CI,
    },
  ],
})
