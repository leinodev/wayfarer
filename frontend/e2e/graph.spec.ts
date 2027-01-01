import { expect, test, type Page } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

async function newGoal(page: Page, dialogName: string, title: string, kind: 'Target' | 'Milestone') {
  const dialog = page.getByRole('dialog', { name: dialogName })
  await dialog.locator('label').filter({ hasText: new RegExp(`^${kind}$`) }).click()
  await dialog.getByLabel('Title').fill(title)
  if (kind === 'Target') await dialog.getByLabel('Target amount').fill('10')
  await dialog.getByRole('button', { name: 'Create goal' }).click()
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
}

async function newGroup(page: Page, name: string) {
  const dialog = page.getByRole('dialog', { name: 'New group' })
  await dialog.getByLabel('Name').fill(name)
  await dialog.getByRole('button', { name: 'Create group' }).click()
  await expect(dialog).toBeHidden()
}

test('subtasks and cross-group links show up on the goal page and in the graph', async ({ page }) => {

  await test.step('register and set up two groups', async () => {
    await signUp(page, 'graph', 'Graph Tester')

    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('button', { name: 'Create a group' }).click()
    await newGroup(page, 'Career')
    await page.getByRole('button', { name: 'New group' }).click()
    await newGroup(page, 'Study')
  })

  await test.step('one goal per group', async () => {
    await page.getByRole('button', { name: /^Career/ }).click()
    await page.getByRole('button', { name: 'New goal' }).click()
    await newGoal(page, 'New goal', 'Apply', 'Target')

    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('button', { name: /^Study/ }).click()
    await page.getByRole('button', { name: 'New goal' }).click()
    await newGoal(page, 'New goal', 'ML course', 'Target')
  })

  await test.step('break the course into a subtask', async () => {
    await page.getByRole('button', { name: 'Add subtask' }).click()
    await newGoal(page, 'New subtask', 'Portfolio', 'Milestone')
    const crumbs = page.getByRole('navigation', { name: 'Breadcrumb' })
    await expect(crumbs.getByRole('link', { name: 'ML course' })).toBeVisible()
  })

  await test.step('link the subtask to a goal in another group', async () => {
    await page.getByRole('button', { name: 'Link a goal' }).click()
    const dialog = page.getByRole('dialog', { name: 'Link a goal' })
    await dialog.locator('label').filter({ hasText: /^Supports$/ }).click()
    await dialog.getByLabel('Goal').selectOption({ label: 'Apply' })
    await dialog.getByRole('button', { name: 'Link goal' }).click()
    await expect(dialog).toBeHidden()
    const row = page.getByRole('listitem').filter({ hasText: 'supports' })
    await expect(row.getByRole('link', { name: 'Apply' })).toBeVisible()
    await expect(page.getByRole('heading', { name: 'Local graph' })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('see it all in the graph and open a goal from it', async () => {
    await page.getByRole('link', { name: 'Graph' }).first().click()
    await expect(page.getByRole('heading', { name: 'Graph', level: 1 })).toBeVisible()
    await expect(page.getByRole('link', { name: /^Goal: Apply/ })).toBeVisible()
    const portfolio = page.getByRole('link', { name: /^Goal: Portfolio, Study/ })
    await expect(portfolio).toBeVisible()
    await expectNoSeriousA11yViolations(page)

    await portfolio.focus()
    await page.keyboard.press('Enter')
    await expect(page.getByRole('heading', { name: 'Portfolio', level: 1 })).toBeVisible()
  })
})
