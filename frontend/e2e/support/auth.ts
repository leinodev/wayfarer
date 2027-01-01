import { readdir, readFile } from 'node:fs/promises'
import path from 'node:path'

import { expect, type Page } from '@playwright/test'

/** Where the API (EMAIL_BACKEND=file) and the job worker write emails; see playwright.config.ts. */
export const OUTBOX_DIR = path.resolve(import.meta.dirname, '../../../backend/.outbox')
export const PASSWORD = 'e2e-password-123'

type Email = { to: string; subject: string; text: string; html: string }

export const uniqueEmail = (prefix: string) =>
  `e2e-${prefix}-${Date.now()}-${Math.random().toString(36).slice(2, 8)}@example.com`

async function emailsTo(to: string): Promise<Email[]> {
  const names = await readdir(OUTBOX_DIR).catch(() => [] as string[])
  const out: Email[] = []
  for (const name of names.filter((n) => n.endsWith('.json')).sort()) {
    const email = JSON.parse(await readFile(path.join(OUTBOX_DIR, name), 'utf8')) as Email
    if (email.to === to) out.push(email)
  }
  return out
}

/** The newest email to `to` (optionally with this subject), waiting for the worker to send it. */
export async function latestEmail(to: string, subject?: RegExp): Promise<Email> {
  let found: Email | undefined
  await expect
    .poll(
      async () => {
        found = (await emailsTo(to)).filter((e) => !subject || subject.test(e.subject)).at(-1)
        return found !== undefined
      },
      { timeout: 15_000, message: `an email to ${to}` },
    )
    .toBe(true)
  return found!
}

/** The first link in the email, as a path the test browser can open (`/signup#token=...`). */
export function linkIn(email: Email): string {
  const match = email.text.match(/https?:\/\/\S+/)
  if (!match) throw new Error(`no link in "${email.subject}"`)
  const url = new URL(match[0])
  return `${url.pathname}${url.search}${url.hash}`
}

/** Sign up through the inbox flow and land on Today. Returns the new account's email. */
/** The hosted suite runs a closed beta: use the run's code when the form asks for one. */
export async function fillInviteCode(page: Page) {
  const code = process.env.E2E_INVITE_CODE
  if (!code) return
  await page.getByLabel('Invite code').fill(code)
}

export async function signUp(page: Page, prefix: string, name = 'E2E Tester'): Promise<string> {
  const email = uniqueEmail(prefix)
  await page.goto('/register')
  await fillInviteCode(page)
  await page.getByLabel('Your name').fill(name)
  await page.getByLabel('Email').fill(email)
  await page.getByRole('button', { name: /create account/i }).click()
  await expect(page.getByRole('heading', { name: 'Check your inbox' })).toBeVisible()
  await page.goto(linkIn(await latestEmail(email)))
  await page.getByLabel('Password').fill(PASSWORD)
  await page.getByRole('button', { name: 'Create account' }).click()
  await skipWelcome(page)
  return email
}

/** A new account starts in the welcome flow; most specs skip it and start from an empty Today. */
export async function skipWelcome(page: Page) {
  await expect(page.getByRole('heading', { name: 'What do you want to work on?' })).toBeVisible()
  await page.getByRole('button', { name: 'Skip for now' }).click()
  await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()
}
