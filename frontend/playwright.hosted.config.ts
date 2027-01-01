import path from 'node:path'

import { defineConfig, devices } from '@playwright/test'

// The hosted service as it launches: billing on (against e2e/support/fake-stripe.mjs), closed
// beta (invite codes) and the feedback link. A separate config so the main suite keeps running
// as self-hosters do (billing off, open sign-up). Its own ports, so it can run beside the main
// suite or a dev server.
const apiPort = process.env.E2E_BILLING_API_PORT ?? '8020'
const webPort = process.env.E2E_BILLING_WEB_PORT ?? '5190'
const stripePort = process.env.E2E_STRIPE_PORT ?? '8791'
const webUrl = `http://localhost:${webPort}`
const webhookSecret = 'whsec_e2e'

const backendEnv = [
  'EMAIL_BACKEND=file',
  `EMAIL_OUTBOX_DIR=${path.resolve(import.meta.dirname, '../backend/.outbox')}`,
  `PUBLIC_BASE_URL=${webUrl}`,
  'EMAIL_REQUESTS_PER_IP=100000',
  'BILLING=stripe',
  'STRIPE_BACKEND=http',
  `STRIPE_API_BASE=http://localhost:${stripePort}`,
  'STRIPE_SECRET_KEY=sk_test_e2e',
  `STRIPE_WEBHOOK_SECRET=${webhookSecret}`,
  'STRIPE_PRICE_PLUS_MONTHLY=price_e2e_monthly',
  'STRIPE_PRICE_PLUS_YEARLY=price_e2e_yearly',
  'STRIPE_PRICE_FOUNDER=price_e2e_founder',
  // One seat: the founder journey buys it, the next one finds it sold out.
  'FOUNDER_SEATS=1',
  'PLAN_FREE_OPEN_GOALS=2',
  'INVITE_ONLY=true',
  'FEEDBACK_URL=mailto:feedback@example.com',
].join(' ')

export default defineConfig({
  testDir: './e2e',
  testMatch: /(billing|beta)\.spec\.ts/,
  // The founder seat and invite codes are shared state: run the journeys one after another.
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  globalSetup: './e2e/support/hosted-setup.ts',
  use: { baseURL: webUrl, trace: 'retain-on-failure', actionTimeout: 10_000, ...devices['Desktop Chrome'] },
  webServer: [
    {
      command: `FAKE_STRIPE_PORT=${stripePort} STRIPE_WEBHOOK_SECRET=${webhookSecret} WEBHOOK_URL=http://localhost:${apiPort}/api/billing/webhook node e2e/support/fake-stripe.mjs`,
      url: `http://localhost:${stripePort}/health`,
      reuseExistingServer: false,
    },
    {
      command: `cd ../backend && ${backendEnv} uv run uvicorn app.main:app --port ${apiPort}`,
      url: `http://localhost:${apiPort}/api/health`,
      reuseExistingServer: false,
    },
    {
      command: `cd ../backend && ${backendEnv} JOB_POLL_SECONDS=0.2 uv run python -m app.jobs worker`,
      wait: { stdout: /worker_started/ },
    },
    {
      command: `API_PROXY_TARGET=http://localhost:${apiPort} pnpm dev --port ${webPort} --strictPort`,
      url: webUrl,
      reuseExistingServer: false,
    },
  ],
})
