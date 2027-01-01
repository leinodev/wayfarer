import { execFileSync } from 'node:child_process'
import path from 'node:path'

import { expect, test } from '@playwright/test'

import { latestEmail, linkIn, PASSWORD, signUp } from './support/auth'

const BACKEND = path.resolve(import.meta.dirname, '../../backend')

test('the legal pages are public', async ({ page }) => {
  for (const [path_, title] of [
    ['/privacy', 'Privacy policy'],
    ['/terms', 'Terms of service'],
    ['/legal', 'Legal notice'],
    ['/subprocessors', 'Subprocessors'],
  ]) {
    await page.goto(path_)
    await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible()
  }
  await page.goto('/register')
  await page.getByRole('link', { name: 'Privacy policy' }).click()
  await expect(page).toHaveURL(/\/privacy$/)
})

async function scheduleDeletion(page: import('@playwright/test').Page) {
  await page.goto('/settings')
  const section = page.getByRole('region', { name: 'Delete account' })
  await section.getByRole('button', { name: 'Delete my account' }).click()
  const dialog = page.getByRole('dialog')
  await dialog.getByLabel('Password').fill(PASSWORD)
  await dialog.getByRole('button', { name: 'Delete my account' }).click()
  await expect(page.getByRole('status').filter({ hasText: 'will be deleted in 7 days' })).toBeVisible()
}

async function signIn(page: import('@playwright/test').Page, email: string) {
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Sign in' }).click()
}

test('delete my account: grace period, cancel, then the purge', async ({ page }) => {
  const email = await signUp(page, 'delete', 'Delete Tester')

  await scheduleDeletion(page)
  const notice = await latestEmail(email, /will be deleted/)
  expect(linkIn(notice)).toMatch(/^\/cancel-deletion#token=/)

  // Signing in during the grace period shows the banner, which cancels.
  await signIn(page, email)
  const banner = page.getByRole('status', { name: 'Account deletion' })
  await expect(banner).toBeVisible()
  await banner.getByRole('button', { name: 'Cancel deletion' }).click()
  await expect(banner).toContainText('will not be deleted')
  await latestEmail(email, /will not be deleted/)

  // Schedule again; an operator purges at once (as the hourly job does after 7 days).
  await scheduleDeletion(page)
  const out = execFileSync('uv', ['run', 'python', '-m', 'app.cli', 'purge-user', '--email', email, '--yes'], {
    cwd: BACKEND,
    encoding: 'utf8',
  })
  expect(out).toContain('purged user')
  await latestEmail(email, /has been deleted/)

  await signIn(page, email)
  await expect(page.getByRole('alert')).toContainText('Invalid email or password')
})

test('download my data, then import it into a new account', async ({ page }) => {
  test.skip(!process.env.E2E_S3, 'needs S3 storage (make db-up starts it)')
  await signUp(page, 'export', 'Export Tester')
  // Something to carry over: a topic with one goal.
  await page.evaluate(async () => {
    const post = (url: string, body: unknown) =>
      fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const group = (await (await post('/api/groups', { name: 'Sea' })).json()) as { id: string }
    await post('/api/goals', { group_id: group.id, title: 'Learn to sail', kind: 'milestone' })
  })

  await page.goto('/settings')
  const data = page.getByRole('region', { name: 'Your data' })
  await data.getByRole('button', { name: 'Download my data' }).click()
  const zipButton = data.getByRole('button', { name: /download zip/i })
  await expect(zipButton).toBeVisible({ timeout: 30_000 })
  const url = await page.evaluate(async () => {
    const res = await fetch('/api/users/me/exports')
    const [latest] = (await res.json()) as { id: string }[]
    const link = await fetch(`/api/users/me/exports/${latest.id}/download`)
    return ((await link.json()) as { url: string }).url
  })
  const zip = Buffer.from(await (await page.request.get(url)).body())
  expect(zip.subarray(0, 2).toString()).toBe('PK')

  await page.context().clearCookies()
  await signUp(page, 'import', 'Import Tester')
  await page.goto('/settings')
  await page
    .getByRole('region', { name: 'Your data' })
    .getByLabel('Import an export')
    .setInputFiles({ name: 'export.zip', mimeType: 'application/zip', buffer: zip })
  await expect(page.getByText(/Imported \d+ items/)).toBeVisible({ timeout: 30_000 })
  await page.goto('/goals')
  await expect(page.getByText('Learn to sail').first()).toBeVisible()
})
