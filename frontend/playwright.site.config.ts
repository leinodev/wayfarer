import { defineConfig, devices } from '@playwright/test'

// The landing page (../site): a production build behind `vite preview`, no API. The app URL is a
// placeholder so the checks can tell links to the app from links within the site.
const port = process.env.E2E_SITE_PORT ?? '4174'
export const APP_URL = 'https://app.example.test'

export default defineConfig({
  testDir: './e2e',
  testMatch: /site\.spec\.ts/,
  reporter: process.env.CI ? 'github' : 'list',
  use: { baseURL: `http://localhost:${port}` },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'] } },
    { name: 'phone', use: { ...devices['Pixel 7'] } },
  ],
  webServer: {
    command: `VITE_APP_URL=${APP_URL} pnpm exec vite build -c vite.site.config.ts && pnpm exec vite preview -c vite.site.config.ts --port ${port} --strictPort`,
    url: `http://localhost:${port}`,
    reuseExistingServer: false,
    timeout: 120_000,
  },
})
