import { expect, test } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

// Needs the API started with MODULES including travelling (places come from the bundled list).
test.skip(!process.env.E2E_MODULES?.includes('travelling'), 'travelling module not enabled for this run')

const iso = (offsetDays: number) => {
  const d = new Date()
  d.setDate(d.getDate() + offsetDays)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

test('travelling: a goal pinned to a place, a trip on the globe, filtered by period', async ({ page }) => {
  // Long journeys around a WebGL globe: they outgrow 30 s when the phone projects share the CPU.
  test.slow()
  const pageErrors: string[] = []
  page.on('pageerror', (e) => pageErrors.push(e.message))

  await test.step('register and create a goal with a place', async () => {
    await signUp(page, 'travel', 'Travel Tester')

    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('button', { name: 'Create a group' }).click()
    const group = page.getByRole('dialog', { name: 'New group' })
    await group.getByLabel('Name').fill('Languages')
    await group.getByRole('button', { name: 'Create group' }).click()
    await expect(group).toBeHidden()
    await page.getByRole('button', { name: /^Languages/ }).click()
    await page.getByRole('button', { name: 'New goal' }).click()
    const dialog = page.getByRole('dialog', { name: 'New goal' })
    await dialog.locator('label').filter({ hasText: /^Milestone$/ }).click()
    await dialog.getByLabel('Title').fill('Learn Portuguese')
    const travel = dialog.getByRole('group', { name: 'Travel' })
    await travel.getByRole('combobox', { name: 'Goal place' }).fill('Lisbon')
    await travel.getByRole('option', { name: 'Lisbon, Portugal' }).click()
    await expect(travel.getByRole('combobox', { name: 'Goal place' })).toHaveValue('Lisbon, PT')
    await dialog.getByRole('button', { name: 'Create goal' }).click()
    await expect(page.getByRole('heading', { name: 'Learn Portuguese', level: 1 })).toBeVisible()
    await expect(page.getByRole('region', { name: 'Travel' })).toContainText('Lisbon, PT')
    await page.getByRole('button', { name: 'Mark complete' }).click()
    await expect(page.getByRole('button', { name: 'Reopen' })).toBeVisible()
  })

  await test.step('the globe ranks Lisbon by completed goals', async () => {
    await page.getByRole('link', { name: 'Travelling' }).first().click()
    await expect(page.getByRole('heading', { name: 'Travelling', level: 1 })).toBeVisible()
    await expect(page.getByRole('img', { name: 'Globe showing 0 trips' })).toBeVisible()
    await expect(page.locator('canvas')).toHaveCount(1)
    const top = page.getByRole('region', { name: 'Most goals completed in' })
    await expect(top.getByRole('listitem', { name: 'Lisbon, PT: 1 completed' })).toBeVisible()
    await expect(page.getByText('No trips in this period')).toBeVisible()
  })

  await test.step('a two-stop trip bound to the goal', async () => {
    await page.getByRole('button', { name: 'New trip' }).click()
    const dialog = page.getByRole('dialog', { name: 'New trip' })
    await dialog.getByLabel('Title', { exact: true }).fill('Portugal')
    await dialog.getByLabel('From', { exact: true }).fill(iso(-10))
    await dialog.getByLabel('To', { exact: true }).fill(iso(-5))
    await dialog.getByRole('combobox', { name: 'Departure' }).fill('Milan')
    await dialog.getByRole('option', { name: 'Milan, Italy' }).click()
    await expect(dialog.getByRole('checkbox', { name: 'Return to departure' })).toBeChecked()
    const stops = dialog.getByRole('list', { name: 'Stops' })
    await stops.getByRole('listitem', { name: 'Stop 1' }).getByRole('combobox', { name: 'Place' }).fill('Lisbon')
    await dialog.getByRole('option', { name: 'Lisbon, Portugal' }).click()
    await dialog.getByRole('button', { name: 'Add stop' }).click()
    await stops.getByRole('listitem', { name: 'Stop 2' }).getByRole('combobox', { name: 'Place' }).fill('Porto')
    await dialog.getByRole('option', { name: 'Porto, Portugal' }).click()
    await dialog.getByRole('checkbox', { name: 'Learn Portuguese' }).check()
    await dialog.getByRole('button', { name: 'Create trip' }).click()
    await expect(dialog).toBeHidden()

    const row = page.getByRole('region', { name: 'Trips in this period' }).getByRole('listitem', { name: 'Portugal' })
    await expect(row).toContainText('Milan → Lisbon → Porto → Milan')
    await expect(row).toContainText('1 goal')
    await expect(page.getByRole('img', { name: 'Globe showing 1 trip' })).toBeVisible()
  })

  await test.step('zoom and turn the globe', async () => {
    for (let i = 0; i < 4; i++) await page.getByRole('button', { name: 'Zoom in' }).click()
    await page.getByRole('img', { name: 'Globe showing 1 trip' }).focus()
    await page.keyboard.press('ArrowLeft')
    await page.keyboard.press('-')
    await page.getByRole('button', { name: 'Reset view' }).click()
    await page.getByRole('group', { name: 'Show' }).locator('label').filter({ hasText: /^Goal places$/ }).click()
  })

  await test.step('periods filter the trips', async () => {
    await page.getByLabel('Period', { exact: true }).selectOption('next_1m')
    await expect(page.getByText('No trips in this period')).toBeVisible()
    await expect(page.getByRole('img', { name: 'Globe showing 0 trips' })).toBeVisible()
    await page.getByLabel('Period', { exact: true }).selectOption('past_1m')
    await expect(page.getByRole('listitem', { name: 'Portugal' })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('the goal shows its trip', async () => {
    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('link', { name: /^Learn Portuguese/ }).first().click()
    const panel = page.getByRole('region', { name: 'Travel' })
    await expect(panel.getByRole('link', { name: 'Portugal' })).toBeVisible()
    await panel.getByRole('link', { name: 'Portugal' }).click()
    await expect(page.getByRole('dialog', { name: 'Edit trip' })).toBeVisible()
  })

  expect(pageErrors).toEqual([])
})
