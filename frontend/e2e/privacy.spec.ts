import { expect, test, type Page } from '@playwright/test'

import { signUp } from './support/auth'

// No page may call a third party: fonts, maps and textures are served by the app itself.
// (A request to Google Fonts sends the visitor's IP address to Google.)

function recordForeignRequests(page: Page, appOrigin: string): string[] {
  const foreign: string[] = []
  page.on('request', (request) => {
    const url = request.url()
    if (url.startsWith('data:') || url.startsWith('blob:')) return
    if (new URL(url).origin !== appOrigin) foreign.push(url)
  })
  return foreign
}

test('app pages make no third-party requests', async ({ page, baseURL }) => {
  const appOrigin = new URL(baseURL!).origin
  const foreign = recordForeignRequests(page, appOrigin)

  await signUp(page, 'privacy', 'Privacy Tester')

  await page.goto('/insights')
  await expect(page.getByRole('heading', { name: 'Insights', level: 1 })).toBeVisible()

  await page.goto('/licences')
  await expect(page.getByRole('heading', { name: 'Licences', level: 1 })).toBeVisible()

  if (process.env.E2E_MODULES?.includes('travelling')) {
    await page.goto('/travelling')
    await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible()
  }
  await page.waitForLoadState('networkidle')

  // The fonts really come from us.
  const families = await page.evaluate(() => getComputedStyle(document.body).fontFamily)
  expect(families).toContain('Inter Variable')
  expect(foreign).toEqual([])
})
