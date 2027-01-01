import { expect, test } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

// Needs the API started with MODULES=finances FINANCES_FX_PROVIDER=off (EUR only, no network).
test.skip(!process.env.E2E_MODULES?.includes('finances'), 'finances module not enabled for this run')

const inDays = (n: number) => {
  const d = new Date()
  d.setDate(d.getDate() + n)
  return d
}
const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

test('incomes and expenses connect, remind on Today, show on the calendar and on the goal', async ({ page }) => {
  const today = iso(inDays(0))
  const soon = iso(inDays(3))

  await test.step('register and create a goal', async () => {
    await signUp(page, 'finances', 'Finance Tester')

    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('button', { name: 'Create a group' }).click()
    const group = page.getByRole('dialog', { name: 'New group' })
    await group.getByLabel('Name').fill('Home')
    await group.getByRole('button', { name: 'Create group' }).click()
    await expect(group).toBeHidden()
    await page.getByRole('button', { name: /^Home/ }).click()
    await page.getByRole('button', { name: 'New goal' }).click()
    const dialog = page.getByRole('dialog', { name: 'New goal' })
    await dialog.locator('label').filter({ hasText: /^Milestone$/ }).click()
    await dialog.getByLabel('Title').fill('Own a flat')
    await dialog.getByRole('button', { name: 'Create goal' }).click()
    await expect(page.getByRole('heading', { name: 'Own a flat', level: 1 })).toBeVisible()
  })

  await test.step('a category with a required field', async () => {
    await page.getByRole('link', { name: 'Finances' }).first().click()
    await expect(page.getByRole('heading', { name: 'Finances', level: 1 })).toBeVisible()
    await page.getByRole('group', { name: 'Section' }).locator('label').filter({ hasText: /^Categories$/ }).click()
    await page.getByRole('button', { name: 'New category' }).click()
    const create = page.getByRole('dialog', { name: 'New category' })
    await create.getByLabel('Name').fill('Housing')
    await create.getByRole('button', { name: 'Create category' }).click()
    await expect(create).toBeHidden()
    await page.getByRole('button', { name: 'Edit Housing' }).click()
    const edit = page.getByRole('dialog', { name: 'Edit category' })
    await edit.getByLabel('New field').fill('Landlord')
    await edit.getByLabel('Required').check()
    await edit.getByRole('button', { name: 'Add field' }).click()
    await expect(edit.getByRole('region', { name: 'Fields' }).getByText('Landlord', { exact: true })).toBeVisible()
    await edit.getByRole('banner').getByRole('button', { name: 'Close' }).click()
    await expect(edit).toBeHidden()
  })

  await test.step('a monthly income and a monthly expense funded by it', async () => {
    await page.getByRole('group', { name: 'Section' }).locator('label').filter({ hasText: /^Items$/ }).click()
    await page.getByRole('button', { name: 'New item' }).click()
    let dialog = page.getByRole('dialog', { name: 'New item' })
    await dialog.getByRole('group', { name: 'Kind' }).locator('label').filter({ hasText: /^Income$/ }).click()
    await dialog.getByLabel('Title').fill('Salary')
    await dialog.getByLabel('Amount').fill('3000')
    await dialog.getByLabel('Frequency').selectOption('monthly')
    await dialog.getByRole('button', { name: 'Create item' }).click()
    await expect(dialog).toBeHidden()

    await page.getByRole('button', { name: 'New item' }).click()
    dialog = page.getByRole('dialog', { name: 'New item' })
    await dialog.getByLabel('Title').fill('Rent')
    await dialog.getByLabel('Amount').fill('900')
    await dialog.getByLabel('Frequency').selectOption('monthly')
    await dialog.getByLabel('Starts').fill(today)
    await dialog.getByLabel('Days before').fill('0')
    await dialog.getByRole('button', { name: 'Add reminder' }).click()
    await dialog.getByLabel('Housing').check()
    await dialog.getByLabel('Landlord').fill('Mrs Example')
    await dialog.getByLabel('Goal').selectOption({ label: 'Own a flat' })
    await dialog.getByRole('button', { name: 'Create item' }).click()
    await expect(dialog).toBeHidden()

    await page.getByRole('region', { name: 'Expenses' }).getByRole('button', { name: 'Rent' }).click()
    dialog = page.getByRole('dialog', { name: 'Edit item' })
    const links = dialog.getByRole('region', { name: 'Funded by' })
    await links.getByLabel('Connect').selectOption({ label: 'Salary' })
    await links.getByRole('button', { name: 'Add' }).click()
    await expect(links.getByRole('button', { name: 'Remove Salary' })).toBeVisible()
    await dialog.getByRole('button', { name: 'Cancel' }).click()
    await expect(dialog).toBeHidden()

    // A bill that starts later: only its advance reminder shows for now.
    await page.getByRole('button', { name: 'New item' }).click()
    dialog = page.getByRole('dialog', { name: 'New item' })
    await dialog.getByLabel('Title').fill('Insurance')
    await dialog.getByLabel('Amount').fill('120')
    await dialog.getByLabel('Frequency').selectOption('annual')
    await dialog.getByLabel('Starts').fill(soon)
    await dialog.getByLabel('Days before').fill('3')
    await dialog.getByRole('button', { name: 'Add reminder' }).click()
    await dialog.getByRole('button', { name: 'Create item' }).click()
    await expect(dialog).toBeHidden()
  })

  await test.step('the overview shows both items and the flow', async () => {
    await page.getByRole('group', { name: 'Section' }).locator('label').filter({ hasText: /^Overview$/ }).click()
    const network = page.getByRole('group', { name: 'Money network' })
    await expect(network.getByRole('link', { name: /^Salary, income/ })).toBeVisible()
    await expect(network.getByRole('link', { name: /^Rent, expense/ })).toBeVisible()
    // Recurring items that start later already belong to the regular budget.
    await expect(network.getByRole('link', { name: /^Insurance, expense/ })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
    await page.getByRole('group', { name: 'View' }).locator('label').filter({ hasText: /^Flow$/ }).click()
    const flow = page.getByRole('group', { name: 'Money flow' })
    await expect(flow.getByText('Unallocated', { exact: true })).toBeVisible()
    await expect(flow.getByText('Rent', { exact: true })).toBeVisible()
    await expect(flow.locator('title').filter({ hasText: /^Salary → Rent: / })).toHaveCount(1)
  })

  await test.step('Today reminds about the bill until it is paid', async () => {
    await page.getByRole('link', { name: 'Today' }).first().click()
    const bills = page.getByRole('region', { name: 'Bills' })
    await expect(bills.getByRole('listitem', { name: 'Rent' })).toContainText('due today')
    await expect(bills.getByRole('listitem', { name: 'Insurance' })).toContainText('due in 3 days')
    await bills.getByRole('button', { name: 'Mark Rent paid' }).click()
    await expect(bills.getByRole('listitem', { name: 'Rent' })).toBeHidden()
    await expect(bills.getByRole('listitem', { name: 'Insurance' })).toBeVisible()
  })

  await test.step('the calendar Money layer shows the bill on its date', async () => {
    await page.goto(`/calendar?view=day&date=${today}`)
    await page.getByRole('group', { name: 'Layers' }).getByRole('button', { name: 'Money' }).click()
    await expect(page.getByRole('link', { name: /Rent/ }).first()).toBeVisible()
  })

  await test.step('the goal shows its money', async () => {
    await page.getByRole('link', { name: 'Goals' }).first().click()
    // The calendar has a "Home" topic filter too: be on Goals before looking for the group.
    await expect(page.getByRole('heading', { name: 'Goals', level: 1 })).toBeVisible()
    await page.getByRole('button', { name: /^Home/ }).click()
    await page.getByRole('link', { name: 'Own a flat' }).first().click()
    const money = page.getByRole('region', { name: 'Money' })
    await expect(money.getByText('Rent')).toBeVisible()
    await expect(money.getByRole('link', { name: 'Open in Finances' })).toBeVisible()
  })
})
