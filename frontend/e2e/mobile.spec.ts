import { expect, test, type Locator, type Page } from '@playwright/test'

import { expectNoSeriousA11yViolations } from './a11y'
import { signUp } from './support/auth'

// Runs in the Pixel 7 and iPhone 14 projects only (see playwright.config.ts), narrowed to the
// 375 px the acceptance criteria name: the smallest phone width still in wide use.
test.use({ viewport: { width: 375, height: 812 } })

const MODULE_PAGES: Record<string, string> = { finances: '/finances', travelling: '/travelling' }
const CORE_PAGES = ['/today', '/goals', '/calendar', '/graph', '/artefacts', '/checkin', '/insights', '/dashboard', '/settings']

/** Creates a group with a daily habit through the API (signed-in page). Returns the goal id. */
async function seedHabit(page: Page, title: string): Promise<string> {
  return page.evaluate(async (title) => {
    const post = (url: string, body: unknown) =>
      fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) })
    const group = (await (await post('/api/groups', { name: 'Health' })).json()) as { id: string }
    const goal = (await (
      await post('/api/goals', { group_id: group.id, title, kind: 'habit', cadence: 'daily', cadence_target: 1 })
    ).json()) as { id: string }
    return goal.id
  }, title)
}

async function expectNoHorizontalScroll(page: Page, path: string) {
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)
  expect(overflow, `${path} scrolls sideways by ${overflow}px`).toBeLessThanOrEqual(0)
}

test('check in and log a habit in at most 6 taps', async ({ page }) => {
  await signUp(page, 'mobile-loop')
  await seedHabit(page, 'Stretch')
  await page.goto('/today')
  await expect(page.getByRole('heading', { name: 'Today', level: 1 })).toBeVisible()
  await expectNoSeriousA11yViolations(page)

  let taps = 0
  const tap = async (target: Locator) => {
    await target.tap()
    taps += 1
  }
  for (const [rating, value] of [['Mood', '4'], ['Energy', '3'], ['Stress', '2'], ['Productivity', '5']]) {
    await tap(page.getByRole('group', { name: rating }).getByText(value, { exact: true }))
  }
  await tap(page.getByRole('button', { name: 'Mark Stretch done for today' }))
  expect(taps).toBeLessThanOrEqual(6)

  await expect(page.getByText('Logged today')).toBeVisible()
  await expect(page.getByText('Checked in')).toBeVisible()
  const saved = await page.evaluate(async () => {
    const today = (await (await fetch('/api/today')).json()) as { checkin: Record<string, number> | null }
    return today.checkin
  })
  expect(saved).toMatchObject({ mood: 4, energy: 3, stress: 2, productivity: 5 })
})

test('the home-screen shortcut opens the quick log on the goal', async ({ page }) => {
  await signUp(page, 'mobile-log')
  const goalId = await seedHabit(page, 'Meditate')
  await page.goto(`/log?goal=${goalId}`)
  const sheet = page.getByRole('dialog', { name: 'Log progress' })
  await expect(sheet.getByLabel('Goal')).toHaveValue(goalId)
  await expect(sheet.getByLabel('Amount')).toHaveAttribute('inputmode', 'decimal')
  await expectNoSeriousA11yViolations(page)
  await sheet.getByRole('button', { name: 'Log progress' }).tap()
  await expect(sheet).toBeHidden()
  await expect(page).toHaveURL(/\/today$/)
  await expect(page.getByText('Logged today')).toBeVisible()
})

test('no page scrolls sideways at 375 px', async ({ page }) => {
  for (const path of ['/login', '/register', '/privacy']) {
    await page.goto(path)
    await expect(page.locator('h1').first()).toBeVisible()
    await expectNoHorizontalScroll(page, path)
  }

  await signUp(page, 'mobile-overflow')
  await seedHabit(page, 'Walk')
  const modules = (process.env.E2E_MODULES ?? '').split(',').filter((m) => m in MODULE_PAGES)
  for (const path of [...CORE_PAGES, ...modules.map((m) => MODULE_PAGES[m])]) {
    await page.goto(path)
    await expect(page.locator('h1').first()).toBeVisible()
    await expectNoHorizontalScroll(page, path)
  }

  await page.goto('/checkin')
  await expect(page.getByRole('group', { name: 'Mood' })).toBeVisible()
  await expectNoSeriousA11yViolations(page)
})
