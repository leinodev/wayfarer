import { expect, test } from '@playwright/test'

// Run with `make ci-pwa` (playwright.pwa.config.ts): a production build behind `vite preview`.
// These are the installability criteria Lighthouse and Chrome check: a linked manifest with
// name, start_url, standalone display and 192/512 icons, plus a service worker that controls
// the page and answers navigations offline.

type Manifest = {
  name: string
  start_url: string
  display: string
  theme_color: string
  icons: { src: string; sizes: string; purpose?: string }[]
  shortcuts: { name: string; url: string }[]
}

test('the manifest makes Wayfarer installable, with shortcuts to log and check in', async ({ page, request }) => {
  await page.goto('/login')
  const href = await page.locator('link[rel="manifest"]').getAttribute('href')
  expect(href).toBeTruthy()
  const manifest = (await (await request.get(href!)).json()) as Manifest
  expect(manifest).toMatchObject({ name: 'Wayfarer', start_url: '/today', display: 'standalone', theme_color: '#0a0f0d' })
  expect(manifest.icons.map((i) => i.sizes)).toEqual(expect.arrayContaining(['192x192', '512x512']))
  expect(manifest.icons.some((i) => i.purpose === 'maskable')).toBe(true)
  for (const icon of manifest.icons) {
    const res = await request.get(icon.src)
    expect(res.headers()['content-type'], icon.src).toBe('image/png')
  }
  expect(manifest.shortcuts.map((s) => [s.name, s.url])).toEqual([
    ['Log progress', '/log'],
    ['Check in', '/checkin'],
  ])
  const touchIcon = await page.locator('link[rel="apple-touch-icon"]').getAttribute('href')
  expect((await request.get(touchIcon!)).ok()).toBe(true)
})

test('the app shell opens offline, and the API is never answered from cache', async ({ page, context }) => {
  await page.goto('/login')
  // Wait for the service worker to install and take control (autoUpdate claims clients).
  await page.evaluate(async () => {
    await navigator.serviceWorker.ready
    if (!navigator.serviceWorker.controller) {
      await new Promise((resolve) => navigator.serviceWorker.addEventListener('controllerchange', resolve))
    }
  })

  const apiFromCache: string[] = []
  page.on('response', (res) => {
    if (new URL(res.url()).pathname.startsWith('/api/') && res.fromServiceWorker()) apiFromCache.push(res.url())
  })

  await context.setOffline(true)
  await page.goto('/checkin')
  // The shell still renders from the service worker, and says why there's no data.
  await expect(page.getByRole('heading', { name: "You're offline" })).toBeVisible()
  await expect(page).toHaveTitle('Wayfarer')
  expect(apiFromCache).toEqual([])
  await context.setOffline(false)
})

test('the service worker handles web push (push-sw.js)', async ({ request }) => {
  const worker = await (await request.get('/sw.js')).text()
  expect(worker).toContain('push-sw.js')
  const push = await request.get('/push-sw.js')
  expect(push.ok()).toBe(true)
  const source = await push.text()
  expect(source).toContain("addEventListener('push'")
  expect(source).toContain("addEventListener('notificationclick'")
})
