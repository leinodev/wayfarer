import { expect, test, type Page } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { latestEmail, signUp } from './support/auth'
import { endTrial, STRIPE } from './support/billing'

const plan = (page: Page) => page.getByRole('region', { name: 'Plan' })

async function upgrade(page: Page, choice: RegExp) {
  await plan(page).getByRole('button', { name: 'Upgrade' }).click()
  const dialog = page.getByRole('dialog', { name: 'Upgrade to Plus' })
  await dialog.getByRole('radio', { name: choice }).check()
  await dialog.getByRole('button', { name: 'Continue to payment' }).click()
  await expect(page.getByRole('heading', { name: 'Fake Stripe Checkout' })).toBeVisible()
  await page.getByRole('button', { name: 'Pay' }).click()
  await expect(page).toHaveURL(/\/settings\?billing=success#plan$/)
}

test('trial to paid, a failed payment, then cancelling in the portal', async ({ page }) => {
  const email = await signUp(page, 'billing', 'Billing Tester')

  await test.step('a new account is on the trial', async () => {
    await page.goto('/settings')
    await expect(plan(page).getByText('Plus trial')).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('upgrade during the trial and pay on Stripe', async () => {
    await upgrade(page, /Monthly/)
    await expect(plan(page).getByRole('status')).toHaveText('Thanks! Plus is active.')
    await expect(plan(page).getByText('Plus', { exact: true })).toBeVisible()
    await expect(plan(page).getByText(/Renews on/)).toBeVisible()
  })

  await test.step('a failed renewal asks for a new card, by email too', async () => {
    endTrial(email) // the trial no longer covers anything: only the subscription counts
    const failed = await page.request.post(`${STRIPE}/test/fail-payment`, { form: { email } })
    expect(failed.ok()).toBe(true)
    await page.goto('/settings')
    await expect(plan(page).getByRole('alert')).toContainText('Your last payment failed')
    const dunning = await latestEmail(email, /payment didn't go through/i)
    expect(dunning.text).toContain('/settings#plan')
  })

  await test.step('cancel in the billing portal: back to Free, nothing deleted', async () => {
    await plan(page).getByRole('button', { name: 'Manage billing' }).click()
    await expect(page.getByRole('heading', { name: 'Fake billing portal' })).toBeVisible()
    await page.getByRole('button', { name: 'Cancel plan' }).click()
    await expect(page).toHaveURL(/\/settings#plan$/)
    await expect(plan(page).getByText('Free', { exact: true })).toBeVisible()
    await expect(plan(page).getByText('0 of 2 open goals')).toBeVisible()
  })
})

test('on Free, a goal over the limit opens the upgrade prompt', async ({ page }) => {
  const email = await signUp(page, 'billing-free', 'Free Tester')
  endTrial(email)
  const group = await page.request.post('/api/groups', { data: { name: 'Limits' } })
  const groupId = (await group.json()).id as string
  for (const title of ['One', 'Two']) {
    const r = await page.request.post('/api/goals', { data: { group_id: groupId, title, kind: 'milestone' } })
    expect(r.status()).toBe(201)
  }

  await page.goto('/goals')
  await page.getByRole('button', { name: /^Limits/ }).click()
  await page.getByRole('button', { name: 'New goal' }).click()
  const form = page.getByRole('dialog', { name: 'New goal' })
  await form.locator('label').filter({ hasText: /^Milestone$/ }).click()
  await form.getByLabel('Title').fill('Three')
  await form.getByRole('button', { name: 'Create goal' }).click()

  const prompt = page.getByRole('dialog', { name: 'Upgrade to Plus' })
  await expect(prompt).toContainText('The Free plan has room for 2 open goals.')
  await expect(prompt.getByRole('radio', { name: /Yearly/ })).toBeChecked()
  await expectNoSeriousA11yViolations(page)
})

test('the founder purchase, then founder sold out', async ({ page, browser }) => {
  await signUp(page, 'founder', 'Founder Tester')
  await page.goto('/settings')
  await upgrade(page, /Founder.*1 left/)
  await expect(plan(page).getByText('Founder: Plus for life')).toBeVisible()
  await expect(plan(page).getByRole('button', { name: 'Upgrade' })).toHaveCount(0)

  const late = await browser.newPage()
  await signUp(late, 'founder-late', 'Late Tester')
  await late.goto('/settings')
  await plan(late).getByRole('button', { name: 'Upgrade' }).click()
  const dialog = late.getByRole('dialog', { name: 'Upgrade to Plus' })
  await expect(dialog.getByRole('radio', { name: /Yearly/ })).toBeVisible()
  await expect(dialog.getByRole('radio', { name: /Founder/ })).toHaveCount(0)
  const refused = await late.request.post('/api/billing/checkout', { data: { plan: 'founder_lifetime' } })
  expect(refused.status()).toBe(409)
  expect((await refused.json()).error.code).toBe('sold_out')
  await late.close()
})
