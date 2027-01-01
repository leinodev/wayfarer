import { expect, test } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']
const inDays = (n: number) => {
  const d = new Date()
  d.setDate(d.getDate() + n)
  return d
}
const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const short = (d: Date) => `${MONTHS[d.getMonth()]} ${d.getDate()}`

test('a dated goal shows on the calendar and can be rescheduled from it', async ({ page }) => {

  await test.step('register and create a goal with a deadline', async () => {
    await signUp(page, 'calendar', 'Calendar Tester')

    await page.getByRole('link', { name: 'Goals' }).first().click()
    await page.getByRole('button', { name: 'Create a group' }).click()
    const group = page.getByRole('dialog', { name: 'New group' })
    await group.getByLabel('Name').fill('Career')
    await group.getByRole('button', { name: 'Create group' }).click()
    await expect(group).toBeHidden()

    await page.getByRole('button', { name: /^Career/ }).click()
    await page.getByRole('button', { name: 'New goal' }).click()
    const dialog = page.getByRole('dialog', { name: 'New goal' })
    await dialog.locator('label').filter({ hasText: /^Milestone$/ }).click()
    await dialog.getByLabel('Title').fill('Ship the portfolio')
    await dialog.getByLabel('Deadline').fill(iso(inDays(3)))
    await dialog.getByRole('button', { name: 'Create goal' }).click()
    await expect(page.getByRole('heading', { name: 'Ship the portfolio', level: 1 })).toBeVisible()
  })

  await test.step('see its bar in the month', async () => {
    await page.getByRole('link', { name: 'Calendar' }).first().click()
    await expect(page.getByRole('heading', { name: 'Calendar', level: 1 })).toBeVisible()
    await expect(page.getByRole('button', { name: /^Ship the portfolio,/ }).first()).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('move the deadline from the timeline', async () => {
    await page.getByRole('group', { name: 'View' }).locator('label').filter({ hasText: /^Timeline$/ }).click()
    await expect(page.getByRole('group', { name: 'Zoom' })).toBeVisible() // the timeline has rendered
    const bar = page.getByRole('button', { name: new RegExp(`^Ship the portfolio, .* – ${short(inDays(3))},`) })
    await expect(bar).toBeVisible()
    await expectNoSeriousA11yViolations(page)
    await bar.click()
    const popover = page.getByRole('dialog', { name: 'Ship the portfolio' })
    await popover.getByLabel('Deadline').fill(iso(inDays(20)))
    await popover.getByRole('button', { name: 'Save dates' }).click()
    await expect(popover).toBeHidden()
    await expect(
      page.getByRole('button', { name: new RegExp(`^Ship the portfolio, .* – ${short(inDays(20))},`) }),
    ).toBeVisible()
  })

  await test.step('open today in the day view', async () => {
    await page.getByRole('group', { name: 'View' }).locator('label').filter({ hasText: /^Day$/ }).click()
    await expect(page.getByRole('region', { name: 'Check-in' })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })
})
