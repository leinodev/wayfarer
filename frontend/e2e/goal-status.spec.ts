import { expect, test, type Page } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

async function newMilestone(page: Page, dialogName: string, title: string, progress?: number) {
  const dialog = page.getByRole('dialog', { name: dialogName })
  await dialog.locator('label').filter({ hasText: /^Milestone$/ }).click()
  await dialog.getByLabel('Title').fill(title)
  await dialog.getByRole('button', { name: 'Create goal' }).click()
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
  if (progress !== undefined) {
    // Progress by hand is set when editing a milestone without a checklist.
    await page.getByRole('button', { name: 'Edit' }).click()
    const edit = page.getByRole('dialog', { name: 'Edit goal' })
    await edit.getByLabel('Progress (%)').fill(String(progress))
    await edit.getByRole('button', { name: 'Save changes' }).click()
    await expect(edit).toBeHidden()
  }
}

async function openGoal(page: Page, title: string) {
  await page.getByRole('link', { name: 'Goals' }).first().click()
  await page.getByRole('button', { name: /^Launch/ }).click()
  await page.getByRole('link', { name: new RegExp(`^${title},`) }).first().click()
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
}

const progressCard = (page: Page) => page.getByRole('progressbar', { name: 'Goal progress' })

test('goal statuses: reasons, automatic blocking and progress from subtasks', async ({ page }) => {
  const pageErrors: string[] = []
  page.on('pageerror', (e) => pageErrors.push(e.message))

  await test.step('register, a goal and three subtasks', async () => {
    await signUp(page, 'status', 'Status Tester')

    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('button', { name: 'Create a group' }).click()
    const group = page.getByRole('dialog', { name: 'New group' })
    await group.getByLabel('Name').fill('Launch')
    await group.getByRole('button', { name: 'Create group' }).click()
    await expect(group).toBeHidden()
    await page.getByRole('button', { name: /^Launch/ }).click()
    await page.getByRole('button', { name: 'New goal' }).click()
    await newMilestone(page, 'New goal', 'Ship app')

    for (const [title, progress] of [['A1', undefined], ['A2', 30], ['A3', undefined]] as const) {
      await page.getByRole('button', { name: 'Add subtask' }).click()
      await newMilestone(page, 'New subtask', title, progress)
      await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Ship app' }).click()
      await expect(page.getByRole('heading', { name: 'Ship app', level: 1 })).toBeVisible()
    }
  })

  await test.step("the parent's progress is the average of its subtasks", async () => {
    await expect(page.getByText('From 3 subtasks').first()).toBeVisible()
    await expect(progressCard(page)).toHaveAttribute('aria-valuenow', '10')
    await page.getByRole('link', { name: /^A3,/ }).click()
    await page.getByRole('button', { name: 'Mark complete' }).click()
    await expect(page.getByRole('button', { name: 'Reopen' })).toBeVisible()
    await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Ship app' }).click()
    await expect(progressCard(page)).toHaveAttribute('aria-valuenow', '43')
  })

  await test.step('a blocks link blocks A1 until the blocker is done', async () => {
    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('button', { name: /^Launch/ }).click()
    await page.getByRole('button', { name: 'New goal' }).click()
    await newMilestone(page, 'New goal', 'Get visa')
    await page.getByRole('button', { name: 'Link a goal' }).click()
    const dialog = page.getByRole('dialog', { name: 'Link a goal' })
    await dialog.locator('label').filter({ hasText: /^Blocks$/ }).click()
    await dialog.getByLabel('Goal').selectOption({ label: 'A1' })
    await dialog.getByRole('button', { name: 'Link goal' }).click()
    await expect(dialog).toBeHidden()

    await openGoal(page, 'A1')
    await expect(page.locator('[data-status="blocked"]')).toHaveText('Blocked')
    await expect(page.getByText('Blocked by Get visa').first()).toBeVisible()
    await page.getByRole('button', { name: 'Status' }).click()
    await page.getByRole('menuitem', { name: 'Active' }).click()
    await expect(page.getByRole('alert')).toHaveText('Still blocked by Get visa')

    await openGoal(page, 'Get visa')
    await page.getByRole('button', { name: 'Mark complete' }).click()
    await expect(page.getByRole('button', { name: 'Reopen' })).toBeVisible()
    await openGoal(page, 'A1')
    await expect(page.locator('[data-status]')).toHaveCount(0)
    const history = page.getByRole('region', { name: 'Status history' })
    await expect(history.getByRole('listitem')).toHaveCount(2)
    await expect(history.getByText('automatic')).toHaveCount(2)
  })

  await test.step('failing a subtask needs a reason and leaves it out of the average', async () => {
    await openGoal(page, 'A2')
    await page.getByRole('button', { name: 'Status' }).click()
    await page.getByRole('menuitem', { name: 'Failed…' }).click()
    const dialog = page.getByRole('dialog', { name: 'Mark as failed' })
    await expect(dialog.getByRole('button', { name: 'Set Failed' })).toBeDisabled()
    await dialog.getByLabel('Why?').fill('Vendor dropped')
    await dialog.getByRole('button', { name: 'Set Failed' }).click()
    await expect(dialog).toBeHidden()
    await expect(page.locator('[data-status="failed"]')).toHaveText('Failed')
    await expect(page.getByText('Vendor dropped').first()).toBeVisible()
    await expectNoSeriousA11yViolations(page)

    await page.getByRole('navigation', { name: 'Breadcrumb' }).getByRole('link', { name: 'Ship app' }).click()
    await expect(progressCard(page)).toHaveAttribute('aria-valuenow', '50')
    await expect(page.getByText('From 2 subtasks').first()).toBeVisible()
  })

  await test.step('cancelling the goal cancels its open subtasks; reopening brings them back', async () => {
    await page.getByRole('button', { name: 'Status' }).click()
    await page.getByRole('menuitem', { name: 'Cancelled…' }).click()
    const dialog = page.getByRole('dialog', { name: 'Mark as cancelled' })
    await expect(dialog).toContainText('Its open subtasks are cancelled too')
    await dialog.getByLabel('Why?').fill('Plans changed')
    await dialog.getByRole('button', { name: 'Set Cancelled' }).click()
    await expect(dialog).toBeHidden()
    await expect(page.locator('[data-status="cancelled"]').first()).toBeVisible()

    await openGoal(page, 'A1')
    await expect(page.locator('[data-status="cancelled"]')).toHaveText('Cancelled')
    await expect(page.getByText('Cancelled with Ship app: Plans changed').first()).toBeVisible()

    await openGoal(page, 'Ship app')
    await page.getByRole('button', { name: 'Status' }).click()
    await page.getByRole('menuitem', { name: 'Active' }).click()
    await expect(page.locator('h1 ~ div [data-status]')).toHaveCount(0)
    await openGoal(page, 'A1')
    await expect(page.locator('[data-status]')).toHaveCount(0)
    await openGoal(page, 'A2')
    await expect(page.locator('[data-status="failed"]')).toHaveText('Failed')
  })

  expect(pageErrors).toEqual([])
})
