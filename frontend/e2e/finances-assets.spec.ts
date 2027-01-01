import { expect, test } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

// Needs the API started with MODULES=finances FINANCES_FX_PROVIDER=off (EUR only, no network).
test.skip(!process.env.E2E_MODULES?.includes('finances'), 'finances module not enabled for this run')

const euros = (n: number) => new Intl.NumberFormat('en-US', { style: 'currency', currency: 'EUR' }).format(n)

test('assets: an unvalued account, a flat that earns rent, net worth kept out of the flows', async ({ page }) => {
  const section = (name: string) => page.getByRole('group', { name: 'Section' }).locator('label').filter({ hasText: new RegExp(`^${name}$`) })

  await test.step('register and open the Assets tab', async () => {
    await signUp(page, 'assets', 'Asset Tester')
    await page.getByRole('link', { name: 'Finances' }).first().click()
    await section('Assets').click()
    await expect(page.getByText('No assets yet')).toBeVisible()
  })

  await test.step('a bank account without a value', async () => {
    await page.getByRole('button', { name: 'New asset' }).click()
    const dialog = page.getByRole('dialog', { name: 'New asset' })
    await dialog.getByLabel('Name').fill('Main account')
    await dialog.getByLabel('Last 4 digits').fill('4821')
    await dialog.getByRole('button', { name: 'Create asset' }).click()
    await expect(dialog).toBeHidden()
    const row = page.getByRole('region', { name: 'Assets' }).getByRole('listitem', { name: 'Main account' })
    await expect(row).toContainText('No value')
  })

  await test.step('a flat worth 250,000 and a mortgage', async () => {
    await page.getByRole('button', { name: 'New asset' }).click()
    let dialog = page.getByRole('dialog', { name: 'New asset' })
    await dialog.getByLabel('Type').selectOption('real_estate')
    await dialog.getByLabel('Kind').selectOption('Flat')
    await dialog.getByLabel('Name').fill('Flat')
    await dialog.getByLabel('Value', { exact: true }).fill('250000')
    await dialog.getByRole('button', { name: 'Create asset' }).click()
    await expect(dialog).toBeHidden()

    await page.getByRole('button', { name: 'New asset' }).click()
    dialog = page.getByRole('dialog', { name: 'New asset' })
    await dialog.getByLabel('Type').selectOption('mortgage')
    await dialog.getByLabel('Name').fill('Mortgage')
    await dialog.getByLabel('Value', { exact: true }).fill('180000')
    await dialog.getByRole('button', { name: 'Create asset' }).click()
    await expect(dialog).toBeHidden()

    const summary = page.getByRole('region', { name: 'Net worth' })
    await expect(summary).toContainText(euros(70000))
    await expect(summary).toContainText('1 without a value')
    await expect(page.getByRole('region', { name: 'Liabilities' }).getByRole('listitem', { name: 'Mortgage' })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('rent comes from the flat', async () => {
    await section('Items').click()
    await page.getByRole('button', { name: 'New item' }).click()
    const dialog = page.getByRole('dialog', { name: 'New item' })
    await dialog.getByRole('group', { name: 'Kind' }).locator('label').filter({ hasText: /^Income$/ }).click()
    await dialog.getByLabel('Title').fill('Tenant rent')
    await dialog.getByLabel('Amount').fill('900')
    await dialog.getByLabel('Frequency').selectOption('monthly')
    await dialog.getByLabel('Comes from asset').selectOption({ label: 'Flat' })
    await dialog.getByRole('button', { name: 'Create item' }).click()
    await expect(dialog).toBeHidden()
    await expect(page.getByRole('region', { name: 'Income' }).getByRole('row', { name: /Tenant rent/ })).toContainText('from Flat')
  })

  await test.step("the overview counts the rent, not the flat's worth", async () => {
    await section('Overview').click()
    const totals = page.getByRole('region', { name: 'Totals' })
    await expect(totals).toContainText(euros(900))
    await expect(totals).not.toContainText('250')
    const network = page.getByRole('group', { name: 'Money network' })
    await expect(network.getByRole('link', { name: /^Flat, asset/ })).toBeVisible()
    await expect(network.getByRole('link', { name: /^Main account/ })).toHaveCount(0) // generates nothing
  })

  await test.step('the flat shows what it generates and its value history', async () => {
    await page.getByRole('group', { name: 'Money network' }).getByRole('link', { name: /^Flat, asset/ }).click()
    const dialog = page.getByRole('dialog', { name: 'Edit asset' })
    await expect(dialog.getByRole('region', { name: 'Generates' }).getByRole('link', { name: 'Tenant rent' })).toBeVisible()
    await expect(dialog.getByRole('region', { name: 'Value history' }).getByRole('listitem')).toHaveCount(1)
  })
})
