import { expect, test } from '@playwright/test'

import { signUp } from './support/auth'

// With no modules enabled the app is exactly core Wayfarer.
test.skip(!!process.env.E2E_MODULES, 'modules are enabled for this run')

test('without modules there is no Finances section', async ({ page }) => {
  await signUp(page, 'core', 'Core Tester')
  await expect(page.getByRole('link', { name: 'Insights' }).first()).toBeVisible()
  await expect(page.getByRole('link', { name: 'Finances' })).toHaveCount(0)
  await expect(page.getByRole('region', { name: 'Bills' })).toHaveCount(0)
  expect((await page.request.get('/api/modules')).status()).toBe(200)
  expect(await (await page.request.get('/api/modules')).json()).toEqual([])
  expect((await page.request.get('/api/finances/items')).status()).toBe(404)
})

test('without modules there is no Travelling section', async ({ page }) => {
  await signUp(page, 'core-trv', 'Core Tester')
  await expect(page.getByRole('link', { name: 'Travelling' })).toHaveCount(0)
  await page.goto('/travelling')
  await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()
  expect((await page.request.get('/api/travelling/trips')).status()).toBe(404)
})
