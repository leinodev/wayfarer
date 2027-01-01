import { expect, test } from '@playwright/test'

import { latestEmail, linkIn, PASSWORD, signUp, uniqueEmail } from './support/auth'

test('the closed beta needs an invite code, and asks for feedback', async ({ page }) => {
  await test.step('no code, no link', async () => {
    await page.goto('/register')
    await expect(page.getByText(/closed beta/i)).toBeVisible()
    await page.getByLabel('Your name').fill('No Code')
    await page.getByLabel('Email').fill(uniqueEmail('nocode'))
    await page.getByRole('button', { name: /create account/i }).click()
    await expect(page.getByText('Enter your invite code')).toBeVisible()
  })

  await test.step('a wrong code is refused on its field', async () => {
    await page.getByLabel('Invite code').fill('WAYF-AAAA-AAAA')
    await page.getByRole('button', { name: /create account/i }).click()
    await expect(page.getByText("That invite code isn't valid")).toBeVisible()
  })

  await test.step('the run’s code works, and the account is made from the email link', async () => {
    const email = uniqueEmail('beta')
    await page.getByLabel('Invite code').fill(process.env.E2E_INVITE_CODE!.toLowerCase())
    await page.getByLabel('Email').fill(email)
    await page.getByRole('button', { name: /create account/i }).click()
    await expect(page.getByRole('heading', { name: 'Check your inbox' })).toBeVisible()
    await page.goto(linkIn(await latestEmail(email)))
    await page.getByLabel('Password').fill(PASSWORD)
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page.getByRole('heading', { name: 'What do you want to work on?' })).toBeVisible()
  })
})

test('signed-in testers can send feedback', async ({ page }) => {
  await signUp(page, 'feedback', 'Feedback Tester')
  await expect(page.getByRole('link', { name: 'Send feedback' }).first()).toHaveAttribute(
    'href',
    'mailto:feedback@example.com',
  )
})

test('Google or Apple cannot open new accounts during the beta', async ({ page }) => {
  await page.goto('/login?error=invite_required')
  await expect(page.getByText(/closed beta: new accounts need an invite code/)).toBeVisible()
})
