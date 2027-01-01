import { expect, test, type Page } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { latestEmail, linkIn, PASSWORD, uniqueEmail } from './support/auth'

/** Register through the inbox flow and stop where a new account lands: the welcome flow. */
async function registerToWelcome(page: Page, prefix: string) {
  const email = uniqueEmail(prefix)
  await page.goto('/register')
  await page.getByLabel('Your name').fill('Onboarding Tester')
  await page.getByLabel('Email').fill(email)
  await page.getByRole('button', { name: /create account/i }).click()
  await page.goto(linkIn(await latestEmail(email)))
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await expect(page.getByRole('heading', { name: 'What do you want to work on?' })).toBeVisible()
  return email
}

test('a new account reaches a non-empty Today through the welcome flow in under 2 minutes', async ({ page }) => {
  const started = Date.now()
  await registerToWelcome(page, 'welcome')
  await expectNoSeriousA11yViolations(page)

  await page.getByRole('checkbox', { name: /Health/ }).check()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('checkbox', { name: /Sleep better/ }).check()
  await expectNoSeriousA11yViolations(page)
  await page.getByRole('button', { name: 'Continue' }).click()
  await expect(page.getByLabel('Check-in time')).toHaveValue('21:00')
  await page.getByRole('button', { name: 'Finish setup' }).click()

  await expect(page.getByRole('heading', { name: 'Log your first step' })).toBeVisible()
  await page.getByRole('button', { name: 'Add 1 to In bed by 23:00' }).click()
  await expect(page.getByText('Logged. Nice start.')).toBeVisible()
  await page.getByRole('button', { name: 'Go to Today' }).click()

  await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()
  const list = page.getByRole('list', { name: 'Prioritized goals' })
  await expect(list.getByText('Sleep 7+ hours')).toBeVisible()
  expect(Date.now() - started).toBeLessThan(120_000)

  // The reminder time from the flow is in Settings.
  await page.goto('/settings')
  await expect(page.getByRole('region', { name: 'Notifications' }).getByLabel('Check-in reminder')).toHaveValue('21:00')

  // Once onboarded, the app never sends the account back to the welcome flow.
  await page.goto('/today')
  await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()
})

test('sample data fills Insights with a correlation, and goes away in one click', async ({ page }) => {
  test.slow()
  await registerToWelcome(page, 'sample')
  await page.getByRole('checkbox', { name: /Learning/ }).check()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('checkbox', { name: /Add sample data to explore/ }).check()
  await page.getByRole('button', { name: 'Continue' }).click()
  await page.getByRole('button', { name: 'Finish setup' }).click()
  await expect(page.getByRole('heading', { name: "You're all set" })).toBeVisible()
  await page.getByRole('button', { name: 'Go to Today' }).click()

  await expect(page.getByRole('region', { name: 'Sample data' })).toBeVisible()
  await page.goto('/insights')
  // A driver or correlation card found in the sample history ("More sleep goes with higher mood").
  const correlation = page.getByRole('article').filter({ hasText: /goes with|comes with|is followed by|go together/ })
  await expect(correlation.first()).toBeVisible()
  await expectNoSeriousA11yViolations(page)

  await page.getByRole('region', { name: 'Sample data' }).getByRole('button', { name: 'Remove sample data' }).click()
  await expect(page.getByRole('region', { name: 'Sample data' })).toBeHidden()
  await expect(page.getByText('Insights unlock as you log')).toBeVisible()
  await page.goto('/goals')
  await expect(page.getByText('Sample: student life')).toHaveCount(0)
})
