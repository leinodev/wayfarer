import { expect, test, type Page } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

// Binding incomes and expenses to trips spans two modules: the journey needs both enabled
// (MODULES=finances,travelling FINANCES_FX_PROVIDER=off); the second test runs finances alone.
const enabled = process.env.E2E_MODULES?.split(',') ?? []
const both = enabled.includes('finances') && enabled.includes('travelling')

const iso = (offsetDays: number) => {
  const d = new Date()
  d.setDate(d.getDate() + offsetDays)
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
}

async function register(page: Page, who: string) {
  await signUp(page, who, 'Trip Money Tester')
}

async function openItems(page: Page) {
  await page.getByRole('link', { name: 'Finances' }).first().click()
  await expect(page.getByRole('heading', { name: 'Finances', level: 1 })).toBeVisible()
  await page.getByRole('group', { name: 'Section' }).locator('label').filter({ hasText: /^Items$/ }).click()
}

test('trip money: bind expenses to a trip from either dialog and see what it cost', async ({ page }) => {
  // Long journeys around a WebGL globe: they outgrow 30 s when the phone projects share the CPU.
  test.slow()
  test.skip(!both, 'needs both finances and travelling')
  const pageErrors: string[] = []
  page.on('pageerror', (e) => pageErrors.push(e.message))

  await test.step('register, an expense not yet on any trip, and a trip', async () => {
    await register(page, 'trip-money')
    await openItems(page)
    await page.getByRole('button', { name: 'New item' }).click()
    const item = page.getByRole('dialog', { name: 'New item' })
    await item.getByLabel('Title').fill('Hotel')
    await item.getByLabel('Amount').fill('300')
    await item.getByLabel('Frequency').selectOption('once')
    // No trips yet, so nothing to pick.
    await expect(item.getByRole('group', { name: 'Trips' })).toHaveCount(0)
    await item.getByRole('button', { name: 'Create item' }).click()
    await expect(item).toBeHidden()

    await page.getByRole('link', { name: 'Travelling' }).first().click()
    await page.getByRole('button', { name: 'New trip' }).click()
    const trip = page.getByRole('dialog', { name: 'New trip' })
    await trip.getByLabel('Title', { exact: true }).fill('Dubai')
    await trip.getByLabel('From', { exact: true }).fill(iso(-10))
    await trip.getByLabel('To', { exact: true }).fill(iso(-3))
    await trip.getByRole('combobox', { name: 'Departure' }).fill('Milan')
    await trip.getByRole('option', { name: 'Milan, Italy' }).click()
    const stops = trip.getByRole('list', { name: 'Stops' })
    await stops.getByRole('listitem', { name: 'Stop 1' }).getByRole('combobox', { name: 'Place' }).fill('Dubai')
    await trip.getByRole('option', { name: 'Dubai, United Arab Emirates' }).first().click()
    await expect(trip.getByRole('group', { name: 'Money' }).getByRole('checkbox', { name: 'Hotel' })).not.toBeChecked()
    await trip.getByRole('button', { name: 'Create trip' }).click()
    await expect(trip).toBeHidden()
    // Nothing bound yet: no totals on the row.
    await expect(page.getByRole('listitem', { name: 'Dubai' })).not.toContainText('Spent')
  })

  await test.step('from the expense dialog: flights go on the trip', async () => {
    await openItems(page)
    await page.getByRole('button', { name: 'New item' }).click()
    const item = page.getByRole('dialog', { name: 'New item' })
    await item.getByLabel('Title').fill('Flights')
    await item.getByLabel('Amount').fill('420')
    await item.getByLabel('Frequency').selectOption('once')
    await item.getByRole('group', { name: 'Trips' }).getByRole('checkbox', { name: /^Dubai/ }).check()
    await item.getByRole('button', { name: 'Create item' }).click()
    await expect(item).toBeHidden()

    await page.getByRole('link', { name: 'Travelling' }).first().click()
    const row = page.getByRole('listitem', { name: 'Dubai' })
    await expect(row).toContainText(/Spent \D*420/)
  })

  await test.step('from the trip dialog: the hotel joins it too', async () => {
    await page.getByRole('button', { name: 'Edit Dubai' }).click()
    const trip = page.getByRole('dialog', { name: 'Edit trip' })
    const money = trip.getByRole('group', { name: 'Money' })
    await expect(money.getByRole('checkbox', { name: 'Flights' })).toBeChecked()
    await money.getByRole('checkbox', { name: 'Hotel' }).check()
    await trip.getByRole('button', { name: 'Save changes' }).click()
    await expect(trip).toBeHidden()
    await expect(page.getByRole('listitem', { name: 'Dubai' })).toContainText(/Spent \D*720/)
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('the expense shows its trip', async () => {
    await openItems(page)
    await page.getByRole('region', { name: 'Expenses' }).getByRole('button', { name: 'Hotel' }).click()
    const item = page.getByRole('dialog', { name: 'Edit item' })
    await expect(item.getByRole('group', { name: 'Trips' }).getByRole('checkbox', { name: /^Dubai/ })).toBeChecked()
  })

  expect(pageErrors).toEqual([])
})

test('trip money: with finances alone there are no trips to pick', async ({ page }) => {
  test.skip(!enabled.includes('finances') || enabled.includes('travelling'), 'needs finances without travelling')
  await register(page, 'trip-money-solo')
  expect(await (await page.request.get('/api/finances/trips')).json()).toEqual([])
  await openItems(page)
  await page.getByRole('button', { name: 'New item' }).click()
  const item = page.getByRole('dialog', { name: 'New item' })
  await expect(item.getByLabel('Title')).toBeVisible()
  await expect(item.getByRole('group', { name: 'Trips' })).toHaveCount(0)
})
