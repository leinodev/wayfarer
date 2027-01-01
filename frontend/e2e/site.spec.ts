import { expect, test } from '@playwright/test'

import { APP_URL } from '../playwright.site.config'
import { expectNoSeriousA11yViolations } from './a11y'

test('the landing page explains, prices and links to the app', async ({ page }) => {
  const outside: string[] = []
  page.on('request', (r) => {
    if (!r.url().startsWith('http://localhost')) outside.push(r.url())
  })
  await page.goto('/')

  await test.step('the pitch and the call to action', async () => {
    await expect(page).toHaveTitle(/Wayfarer/)
    await expect(page.getByRole('heading', { level: 1 })).toHaveText('Find out what actually moves your goals')
    await expect(page.getByRole('link', { name: 'Start free' }).first()).toHaveAttribute('href', `${APP_URL}/register`)
  })

  await test.step('an insight with its evidence and the goal graph', async () => {
    const insight = page.getByRole('figure', { name: 'An example insight' })
    await expect(insight).toContainText('Days compared')
    await expect(page.getByRole('img', { name: /goal graph/i })).toBeVisible()
  })

  await test.step('pricing matches the app', async () => {
    const pricing = page.locator('#pricing')
    for (const text of ['€0', '€5', '€39', '€99', '10 open goals', '30 days of insight history', '100 MB of files']) {
      await expect(pricing).toContainText(text)
    }
  })

  await test.step('privacy, FAQ and the legal pages', async () => {
    await expect(page.getByRole('heading', { name: 'Your data stays yours' })).toBeVisible()
    await page.getByText('Can I host it myself?').click()
    await expect(page.getByText(/one Docker Compose file/)).toBeVisible()
    const legal = page.getByRole('navigation', { name: 'Legal' })
    await expect(legal.getByRole('link', { name: 'Terms' })).toHaveAttribute('href', `${APP_URL}/terms`)
    await expect(legal.getByRole('link', { name: 'Privacy' })).toHaveAttribute('href', `${APP_URL}/privacy`)
  })

  await test.step('accessible, and nothing loads from anywhere else', async () => {
    await expectNoSeriousA11yViolations(page)
    expect(outside).toEqual([])
  })
})

test('the globe renders, or the compass stands in for it', async ({ page }) => {
  await page.goto('/')
  const hasGlobe = await page.evaluate(() => document.documentElement.classList.contains('has-globe'))
  if (hasGlobe) {
    await expect(page.locator('[data-globe]')).toHaveAttribute('data-state', 'moving')
  } else {
    await expect(page.locator('.globe-fallback')).toBeVisible()
  }
})

test('the globe holds still for reduced motion', async ({ browser }) => {
  const context = await browser.newContext({ reducedMotion: 'reduce' })
  const page = await context.newPage()
  await page.goto('/')
  const hasGlobe = await page.evaluate(() => document.documentElement.classList.contains('has-globe'))
  test.skip(!hasGlobe, 'no WebGL in this browser')
  await expect(page.locator('[data-globe]')).toHaveAttribute('data-state', 'still')
  await context.close()
})
