import { execFileSync } from 'node:child_process'
import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'

import { expect, test, type Page } from '@playwright/test'

import { latestEmail, OUTBOX_DIR, signUp } from './support/auth'

const BACKEND = path.resolve(import.meta.dirname, '../../backend')
const PUSH_DIR = path.join(OUTBOX_DIR, 'push')

type Push = { endpoint: string; title: string; body: string; url: string }

/** Real push needs the browser vendor's push service; stand in for this browser's subscription. */
async function stubPush(page: Page, endpoint: string) {
  await page.addInitScript((endpoint) => {
    const subscription = {
      endpoint,
      toJSON: () => ({ endpoint, keys: { p256dh: 'BE2EKey', auth: 'e2e-auth' } }),
    }
    Object.defineProperty(Notification, 'permission', { get: () => 'granted' })
    Notification.requestPermission = async () => 'granted'
    PushManager.prototype.getSubscription = async () => null
    PushManager.prototype.subscribe = async () => subscription as unknown as PushSubscription
  }, endpoint)
}

async function pushesTo(endpoint: string): Promise<Push[]> {
  const names = await readdir(PUSH_DIR).catch(() => [] as string[])
  const out: Push[] = []
  for (const name of names.filter((n) => n.endsWith('.json')).sort()) {
    const push = JSON.parse(await readFile(path.join(PUSH_DIR, name), 'utf8')) as Push
    if (push.endpoint === endpoint) out.push(push)
  }
  return out
}

test('turn on reminders, get a test by push and email, then unsubscribe in one click', async ({ page }) => {
  test.slow()
  const endpoint = `https://push.example/e2e-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`
  await stubPush(page, endpoint)
  const email = await signUp(page, 'notify', 'Notify Tester')

  await page.goto('/settings')
  const section = page.getByRole('region', { name: 'Notifications' })
  await section.getByRole('checkbox', { name: 'Email' }).check()
  await section.getByRole('checkbox', { name: 'Push notifications on this device' }).check()
  await section.getByLabel('Habits due today').fill('08:30')
  await section.getByRole('button', { name: 'Save notification settings' }).click()
  await expect(section.getByText('Saved')).toBeVisible()

  await section.getByRole('button', { name: 'Send a test notification' }).click()
  await expect(section.getByText('Sent to 1 device and your email.')).toBeVisible()
  await expect.poll(async () => (await pushesTo(endpoint)).map((p) => p.title)).toEqual(['Notifications work'])
  const testEmail = await latestEmail(email, /^Notifications work$/)

  // A reminder through the same path the scheduler uses.
  const out = execFileSync('uv', ['run', 'python', '-m', 'app.cli', 'notify-now', '--email', email, '--kind', 'checkin'], {
    cwd: BACKEND,
    encoding: 'utf8',
    env: { ...process.env, PUSH_BACKEND: 'file', EMAIL_BACKEND: 'file', EMAIL_OUTBOX_DIR: OUTBOX_DIR },
  })
  expect(out).toContain('delivered checkin')
  await latestEmail(email, /^Time for your check-in$/)
  await expect.poll(async () => (await pushesTo(endpoint)).map((p) => p.url)).toContain('/checkin')

  // The unsubscribe link in the footer asks before it changes anything.
  const link = testEmail.text.match(/https?:\/\/\S+\/unsubscribe#token=\S+/)?.[0]
  expect(link).toBeTruthy()
  const url = new URL(link!)
  await page.goto(`${url.pathname}${url.hash}`)
  await page.getByRole('button', { name: 'Unsubscribe' }).click()
  await expect(page.getByText("You won't get reminder emails any more.")).toBeVisible()

  await page.goto('/settings')
  await expect(page.getByRole('region', { name: 'Notifications' }).getByRole('checkbox', { name: 'Email' })).not.toBeChecked()
})

test('mail clients unsubscribe with one POST; GETs change nothing', async ({ page, request }) => {
  const email = await signUp(page, 'oneclick', 'One Click')
  await page.goto('/settings')
  const section = page.getByRole('region', { name: 'Notifications' })
  await section.getByRole('checkbox', { name: 'Email' }).check()
  await section.getByRole('button', { name: 'Save notification settings' }).click()
  await expect(section.getByText('Saved')).toBeVisible()
  await section.getByRole('button', { name: 'Send a test notification' }).click()

  const sent = (await latestEmail(email, /^Notifications work$/)) as unknown as { headers: [string, string][] }
  const headers = Object.fromEntries(sent.headers)
  expect(headers['List-Unsubscribe-Post']).toBe('List-Unsubscribe=One-Click')
  const target = headers['List-Unsubscribe'].replace(/^<|>$/g, '')

  expect((await request.get(target)).status()).toBe(405)
  const r = await request.post(target, {
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    data: 'List-Unsubscribe=One-Click',
  })
  expect(r.status()).toBe(200)
  await page.reload()
  await expect(page.getByRole('region', { name: 'Notifications' }).getByRole('checkbox', { name: 'Email' })).not.toBeChecked()
})
