import { defineConfig, devices } from '@playwright/test'

// The service worker only exists in a production build, so this runs against `vite preview`
// (no API behind it: the checks are about the installable shell, not data).
const port = process.env.E2E_PWA_PORT ?? '4173'

export default defineConfig({
  testDir: './e2e',
  testMatch: /pwa\.spec\.ts/,
  reporter: process.env.CI ? 'github' : 'list',
  use: { baseURL: `http://localhost:${port}`, ...devices['Pixel 7'] },
  webServer: {
    command: `pnpm build && pnpm preview --port ${port} --strictPort`,
    url: `http://localhost:${port}`,
    reuseExistingServer: false,
    timeout: 180_000,
  },
})
