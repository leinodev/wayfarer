import { expect, test, type Page } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { latestEmail, linkIn, PASSWORD, signUp, skipWelcome, uniqueEmail } from './support/auth'

async function signOut(page: Page) {
  await page.getByRole('complementary').getByRole('button', { name: 'Sign out' }).click()
  await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible()
}

async function signIn(page: Page, email: string, password: string) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

test('sign up through the inbox, then recover a forgotten password', async ({ page }) => {
  const email = uniqueEmail('accounts')

  await test.step('register: no password yet, a link instead', async () => {
    await page.goto('/register')
    await expectNoSeriousA11yViolations(page)
    await page.getByLabel('Your name').fill('Account Tester')
    await page.getByLabel('Email').fill(email)
    await page.getByRole('button', { name: /create account/i }).click()
    await expect(page.getByRole('heading', { name: 'Check your inbox' })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('open the link, choose a password, skip the welcome and land on Today', async () => {
    const link = linkIn(await latestEmail(email, /finish creating/i))
    expect(link).toMatch(/^\/signup#token=/)
    await page.goto(link)
    await expect(page).toHaveURL(/\/signup$/) // the token leaves the address bar
    await expectNoSeriousA11yViolations(page)
    await page.getByLabel('Password').fill(PASSWORD)
    await page.getByRole('button', { name: 'Create account' }).click()
    await expectNoSeriousA11yViolations(page) // the welcome flow
    await skipWelcome(page)
    // The link proved the address, so there is nothing to confirm.
    await expect(page.getByRole('status', { name: 'Confirm your email' })).toHaveCount(0)
  })

  await test.step('the link works once', async () => {
    const link = linkIn(await latestEmail(email, /finish creating/i))
    await signOut(page)
    await page.goto(link)
    await page.getByLabel('Password').fill('another-password-1')
    await page.getByRole('button', { name: 'Create account' }).click()
    await expect(page.getByText(/expired or has already been used/i)).toBeVisible()
  })

  await test.step('registering again only sends a "you already have an account" email', async () => {
    await page.goto('/register')
    await page.getByLabel('Your name').fill('Someone Else')
    await page.getByLabel('Email').fill(email)
    await page.getByRole('button', { name: /create account/i }).click()
    await expect(page.getByRole('heading', { name: 'Check your inbox' })).toBeVisible()
    await latestEmail(email, /already have a wayfarer account/i)
  })

  await test.step('forgot password -> reset link -> new password', async () => {
    await page.goto('/login')
    await page.getByRole('link', { name: 'Forgot password?' }).click()
    await expectNoSeriousA11yViolations(page)
    await page.getByLabel('Email').fill(email)
    await page.getByRole('button', { name: 'Send reset link' }).click()
    await expect(page.getByRole('heading', { name: 'Check your inbox' })).toBeVisible()

    await page.goto(linkIn(await latestEmail(email, /reset your wayfarer password/i)))
    await expectNoSeriousA11yViolations(page)
    await page.getByLabel('New password').fill('brand-new-password-1')
    await page.getByRole('button', { name: 'Set password' }).click()
    await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()
  })

  await test.step('the old password no longer works; the new one does', async () => {
    await signOut(page)
    await signIn(page, email, PASSWORD)
    await expect(page.getByRole('alert')).toContainText(/invalid email or password/i)
    await signIn(page, email, 'brand-new-password-1')
    await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()
  })
})

test('change email from Settings, then sign out everywhere', async ({ page, browser }) => {
  const email = await signUp(page, 'settings', 'Settings Tester')
  const newEmail = uniqueEmail('settings-new')

  await test.step('Settings has every section and passes axe', async () => {
    await page.getByRole('complementary').getByRole('link', { name: 'Settings' }).click()
    await expect(page.getByRole('heading', { name: 'Settings', level: 1 })).toBeVisible()
    await expect(page.getByRole('region', { name: 'Sessions' })).toBeVisible()
    await expectNoSeriousA11yViolations(page)
  })

  await test.step('ask to change the email; the old address is told', async () => {
    const section = page.getByRole('region', { name: 'Email' })
    await section.getByLabel('New email').fill(newEmail)
    await section.getByLabel('Password').fill(PASSWORD)
    await section.getByRole('button', { name: 'Send confirmation link' }).click()
    await expect(section.getByText(`Check ${newEmail} for a link`, { exact: false })).toBeVisible()
    await latestEmail(email, /being changed/i)
  })

  await test.step('the link switches the address', async () => {
    await page.goto(linkIn(await latestEmail(newEmail, /confirm your new email/i)))
    await expect(page.getByText(`Your email is now ${newEmail}`)).toBeVisible()
  })

  await test.step('sign out everywhere ends other sessions too', async () => {
    const other = await browser.newContext()
    const otherPage = await other.newPage()
    await signIn(otherPage, newEmail, PASSWORD)
    await expect(otherPage.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()

    await page.goto('/settings')
    await page.getByRole('button', { name: 'Sign out everywhere' }).click()
    await expect(page.getByRole('heading', { name: 'Welcome back' })).toBeVisible()

    await otherPage.reload()
    await expect(otherPage.getByRole('heading', { name: 'Welcome back' })).toBeVisible()
    await other.close()
  })
})

async function continueWithGoogle(page: Page, googleEmail: string) {
  await page.getByRole('link', { name: 'Continue with Google' }).click()
  await expect(page.getByRole('heading', { name: 'Choose an account' })).toBeVisible()
  await page.getByLabel('Google email').fill(googleEmail)
  await page.getByRole('button', { name: 'Continue' }).click()
}

test('Google: a new account in one step, connected in Settings', async ({ page }) => {
  const googleEmail = uniqueEmail('google')
  await page.goto('/login')
  await continueWithGoogle(page, googleEmail)
  await skipWelcome(page)

  await page.goto('/settings')
  const accounts = page.getByRole('region', { name: 'Connected accounts' })
  await expect(accounts.getByText(`Connected as ${googleEmail}`)).toBeVisible()
  // The only way in, so it can't be disconnected until there is a password.
  await accounts.getByRole('button', { name: 'Disconnect Google' }).click()
  await expect(accounts.getByRole('alert')).toContainText(/only way/i)

  const password = page.getByRole('region', { name: 'Password' })
  await password.getByLabel('New password').fill(PASSWORD)
  await password.getByRole('button', { name: 'Set password' }).click()
  await expect(password.getByText(/password saved/i)).toBeVisible()
  await accounts.getByRole('button', { name: 'Disconnect Google' }).click()
  await expect(accounts.getByRole('link', { name: 'Connect Google' })).toBeVisible()
})

test('Google with the email of an existing account asks for its password first', async ({ page }) => {
  const email = await signUp(page, 'link', 'Link Tester')
  await signOut(page)

  await continueWithGoogle(page, email)
  await expect(page.getByRole('heading', { name: 'Connect Google' })).toBeVisible()
  await expect(page).toHaveURL(/\/link-account$/)
  await expectNoSeriousA11yViolations(page)
  await page.getByLabel('Password').fill('not-the-password')
  await page.getByRole('button', { name: 'Connect and sign in' }).click()
  await expect(page.getByRole('alert')).toBeVisible()
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Connect and sign in' }).click()
  await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()

  // Next time Google signs straight in.
  await signOut(page)
  await continueWithGoogle(page, email)
  await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()
})
