import { expect, test } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

test('a new user sets up a goal, logs progress and sees it everywhere', async ({ page }) => {

  await test.step('register', async () => {
    await signUp(page, 'smoke', 'E2E Tester')
  })

  await test.step('create a group and a habit', async () => {
    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('button', { name: 'Create a group' }).click()
    const groupDialog = page.getByRole('dialog', { name: 'New group' })
    await groupDialog.getByLabel('Name').fill('Health')
    await groupDialog.getByRole('button', { name: 'Create group' }).click()
    await expect(groupDialog).toBeHidden()

    await page.getByRole('button', { name: 'New goal' }).click()
    const goalDialog = page.getByRole('dialog', { name: 'New goal' })
    // The radio itself is visually hidden; users click its pill (the label).
    await goalDialog.locator('label').filter({ hasText: 'Habit' }).click()
    await expect(goalDialog.getByRole('radio', { name: 'Habit' })).toBeChecked()
    await goalDialog.getByLabel('Title').fill('Workout')
    await goalDialog.getByRole('button', { name: 'Create goal' }).click()
    await expect(goalDialog).toBeHidden()
    // A new goal opens on its own page.
    await expect(page.getByRole('heading', { name: 'Workout', level: 1 })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('log today from the quick log', async () => {
    await page.getByRole('button', { name: 'Log progress' }).first().click()
    const dialog = page.getByRole('dialog', { name: 'Log progress' })
    await dialog.getByLabel('Goal').selectOption({ label: 'Workout' })
    await dialog.getByRole('button', { name: 'Log progress' }).click()
    await expect(dialog).toBeHidden()
  })

  await test.step('Today reflects it', async () => {
    await page.getByRole('link', { name: 'Today' }).first().click()
    await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()
    await expect(page.getByText(/Workout/).first()).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('Check-in page is usable', async () => {
    await page.getByRole('link', { name: 'Check-in' }).first().click()
    await expect(page.getByRole('group', { name: 'Mood' })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('Insights explains it needs more data', async () => {
    await page.getByRole('link', { name: 'Insights' }).first().click()
    await expect(page.getByText('Insights unlock as you log')).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('Dashboard shows the KPIs', async () => {
    await page.getByRole('link', { name: 'Dashboard' }).first().click()
    await expect(page.getByText('Active goals').first()).toBeVisible()
    await expect(page.getByText('Habit completion').first()).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('sign out', async () => {
    await page.getByRole('button', { name: 'Sign out' }).first().click()
    await expect(page).toHaveURL(/\/login$/)
    await expectNoSeriousA11yViolations(page)
    await page.goto('/')
    await expect(page).toHaveURL(/\/login/)
  })
})
