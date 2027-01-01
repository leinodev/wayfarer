import { expect, test, type Page } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

// 1×1 transparent PNG.
const TINY_PNG = Buffer.from(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNkYAAAAAYAAjCB0C8AAAAASUVORK5CYII=',
  'base64',
)

async function register(page: Page, name: string) {
  await signUp(page, name, 'Artefact Tester')
}

async function newGroupAndGoal(page: Page, group: string, goal: string) {
  await page.getByRole('link', { name: 'Goals' }).first().click()
  // A fresh account: the empty state offers the first group.
  await page.getByRole('button', { name: 'Create a group' }).click()
  const groupDialog = page.getByRole('dialog', { name: 'New group' })
  await groupDialog.getByLabel('Name').fill(group)
  await groupDialog.getByRole('button', { name: 'Create group' }).click()
  await expect(groupDialog).toBeHidden()
  await newGoal(page, group, goal)
}

async function newGoal(page: Page, group: string, title: string) {
  await page.getByRole('link', { name: 'Goals' }).first().click()
  await page.getByRole('button', { name: new RegExp(`^${group}`) }).click()
  await page.getByRole('button', { name: 'New goal' }).click()
  const dialog = page.getByRole('dialog', { name: 'New goal' })
  await dialog.locator('label').filter({ hasText: /^Milestone$/ }).click()
  await dialog.getByLabel('Title').fill(title)
  await dialog.getByRole('button', { name: 'Create goal' }).click()
  await expect(dialog).toBeHidden()
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
}

async function newArtefact(page: Page, title: string) {
  await page.getByRole('button', { name: 'New artefact' }).click()
  const dialog = page.getByRole('dialog', { name: 'New artefact' })
  await dialog.getByLabel('Title').fill(title)
  await dialog.getByRole('button', { name: 'Create' }).click()
  await expect(page.getByRole('heading', { name: title, level: 1 })).toBeVisible()
}

test('artefacts link to each other and follow their goals into the shadow graph', async ({ page }) => {
  await test.step('two linked goals', async () => {
    await register(page, 'artefacts')
    await newGroupAndGoal(page, 'Career', 'Apply')
    await newGoal(page, 'Career', 'Portfolio')
    await page.getByRole('button', { name: 'Link a goal' }).click()
    const dialog = page.getByRole('dialog', { name: 'Link a goal' })
    await dialog.locator('label').filter({ hasText: /^Supports$/ }).click()
    await dialog.getByLabel('Goal').selectOption({ label: 'Apply' })
    await dialog.getByRole('button', { name: 'Link goal' }).click()
    await expect(dialog).toBeHidden()
  })

  await test.step('an artefact on each goal, the first linking the second', async () => {
    await newArtefact(page, 'First note')
    await page.getByRole('link', { name: 'Portfolio' }).first().click()
    await expect(page.getByRole('heading', { name: 'Portfolio', level: 1 })).toBeVisible()

    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('button', { name: /^Career/ }).click()
    await page.getByRole('link', { name: 'Apply' }).first().click()
    await newArtefact(page, 'Second note')

    await page.goto('/artefacts')
    await page.getByRole('link', { name: 'First note' }).click()
    await page.getByRole('textbox', { name: 'Markdown' }).fill('Next: [[Second note]]')
    await page.getByRole('button', { name: 'Save' }).click()
    await expect(page.getByText('Saved', { exact: true })).toBeVisible()
    await expect(page.getByRole('region', { name: 'Preview' }).getByRole('link', { name: 'Second note' })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('the second sees the backlink and the goal relation', async () => {
    await page.getByRole('region', { name: 'Preview' }).getByRole('link', { name: 'Second note' }).click()
    await expect(page.getByRole('heading', { name: 'Second note', level: 1 })).toBeVisible()
    await expect(page.getByRole('region', { name: 'Linked from' }).getByRole('link', { name: 'First note' })).toBeVisible()
    const related = page.getByRole('region', { name: 'Related through goals' })
    await expect(related.getByText('Apply is supported by Portfolio')).toBeVisible()
  })

  await test.step('both layers in the graph', async () => {
    await page.getByRole('link', { name: 'Graph' }).first().click()
    await page.locator('label').filter({ hasText: /^Both$/ }).click()
    await expect(page.getByRole('link', { name: /^Artefact: First note, on Portfolio/ })).toBeVisible()
    await expect(page.getByRole('link', { name: /^Goal: Portfolio/ })).toBeVisible()
    await expect(page).toHaveURL(/layer=both/)
    await expectNoSeriousA11yViolations(page)
  })
})

test('a pasted-in file is stored and embedded', async ({ page }) => {
  test.skip(!process.env.E2E_S3, 'needs S3 storage (make db-up starts it)')
  await register(page, 'files')
  await newGroupAndGoal(page, 'Study', 'Course')
  await newArtefact(page, 'Diagrams')
  await page.getByLabel('Attach file').setInputFiles({ name: 'tiny.png', mimeType: 'image/png', buffer: TINY_PNG })
  await expect(page.getByRole('textbox', { name: 'Markdown' })).toHaveValue(/!\[tiny\.png\]\(file:[0-9a-f-]+\)/)
  await expect(page.getByRole('region', { name: 'Preview' }).locator('img[alt="tiny.png"]')).toBeVisible()
  await expect(page.getByRole('listitem', { name: 'tiny.png' })).toBeVisible()
  await page.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByText('Saved', { exact: true })).toBeVisible()
})
