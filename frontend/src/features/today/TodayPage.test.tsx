import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  FIXED_NOW,
  makeCheckin,
  makeGroup,
  makeTodayItem,
  type Checkin,
  type TodayData,
  type TodayItem,
} from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { listenForInstallPrompt } from '@/lib/pwa'
import { renderPage } from '@/test/utils'
import { mobileViewport } from '@/test/viewport'

import { TodayPage } from './TodayPage'

const internship = makeGroup({ name: 'Internship', color: 'sky' })
const health = makeGroup({ name: 'Health', color: 'rose' })

const visa = makeTodayItem({
  goal: { title: 'Get my visa done', kind: 'milestone', priority: 1, progress: 0.33, progress_label: '1 / 3 steps', group_id: internship.id },
  group: { id: internship.id, name: 'Internship', color: 'sky' },
  state: 'due_soon',
  reasons: [{ text: 'Due in 3 days', tone: 'warn' }, { text: '40% behind pace', tone: 'danger' }],
  next_step: { id: 'step-1', title: 'Collect documents' },
})
const workout = makeTodayItem({
  goal: { title: 'Workout', kind: 'habit', cadence: 'weekly', cadence_target: 4, progress_label: '2 / 4 this week', group_id: health.id },
  group: { id: health.id, name: 'Health', color: 'rose' },
  state: 'habit_due',
  reasons: [{ text: '2 of 4 left · 5 days left this week', tone: 'warn' }],
})
const water = makeTodayItem({
  goal: { title: 'Drink water', kind: 'habit', cadence: 'daily', min_daily_value: 8, unit: 'glasses', progress_label: '3 / 8 today', group_id: health.id },
  group: { id: health.id, name: 'Health', color: 'rose' },
  state: 'habit_due',
  logged_today: 3,
})
const applications = makeTodayItem({
  goal: { title: 'Apply to internships', kind: 'target', unit: 'applications', group_id: internship.id },
  group: { id: internship.id, name: 'Internship', color: 'sky' },
})

function todayData(items: TodayItem[], checkin: Checkin | null = null): TodayData {
  return {
    date: '2026-10-14',
    checkin,
    items,
    summary: { urgent: 1, habits_due: 1, habits_done: 0 },
  }
}

function setup(data: TodayData = todayData([visa, workout, applications])) {
  mockSignedIn()
  const requests: URLSearchParams[] = []
  server.use(
    http.get(api('/today'), ({ request }) => {
      requests.push(new URL(request.url).searchParams)
      return HttpResponse.json(data)
    }),
    http.get(api('/groups'), () => HttpResponse.json([internship, health])),
    http.get(api('/checkins/2026-10-14'), () =>
      data.checkin ? HttpResponse.json(data.checkin) : apiError(404, 'not_found', 'none'),
    ),
  )
  return { ...renderPage(<TodayPage />, '/today', [{ path: '/goals/:id', element: <p>goal page</p> }]), requests }
}

describe('TodayPage', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(FIXED_NOW)
  })
  afterEach(() => vi.useRealTimers())

  it('lists goals in the order the server ranked them, with reasons', async () => {
    setup()
    const list = await screen.findByRole('list', { name: 'Prioritized goals' })
    const rows = within(list).getAllByRole('listitem')
    expect(rows.map((r) => within(r).getByRole('link').textContent)).toEqual([
      'Get my visa done',
      'Workout',
      'Apply to internships',
    ])
    expect(rows[0]).toHaveTextContent('Internship')
    expect(rows[0]).toHaveTextContent('Due in 3 days')
    expect(rows[0]).toHaveTextContent('40% behind pace')
    expect(rows[0]).toHaveTextContent('1 / 3 steps')
    expect(screen.getByText('1 urgent · 1 habit left today')).toBeInTheDocument()
  })

  it("shows today's date and asks for the check-in", async () => {
    setup()
    expect(await screen.findByText('Wednesday, October 14')).toBeInTheDocument()
    expect(await screen.findByRole('group', { name: 'Mood' })).toBeInTheDocument()
  })

  it('collapses a complete check-in into a summary', async () => {
    const done = makeCheckin({ mood: 4, energy: 3, stress: 2, productivity: 5 })
    const { user } = setup(todayData([visa], done))
    expect(await screen.findByText('Checked in')).toBeInTheDocument()
    expect(screen.queryByRole('group', { name: 'Mood' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Edit check-in' }))
    expect(await screen.findByRole('group', { name: 'Mood' })).toBeInTheDocument()
  })

  it('re-sorts and filters through the API', async () => {
    const { user, requests } = setup()
    await screen.findByRole('list', { name: 'Prioritized goals' })
    expect(requests[0].get('sort')).toBe('urgency')
    await user.selectOptions(screen.getByLabelText('Sort by'), 'deadline')
    await vi.waitFor(() => expect(requests.at(-1)?.get('sort')).toBe('deadline'))
    await user.selectOptions(screen.getByLabelText('Group'), health.id)
    await vi.waitFor(() => expect(requests.at(-1)?.get('group_id')).toBe(health.id))
  })

  it('marks a habit done for today in one tap', async () => {
    let call: { url: string; body: unknown } | undefined
    server.use(
      http.post(api(`/goals/${workout.goal.id}/entries/:day/increment`), async ({ request }) => {
        call = { url: request.url, body: await request.json() }
        return HttpResponse.json({ entry_date: '2026-10-14', value: 1, note: null, progress: 0.75, progress_label: '3 / 4 this week', target_reached: false })
      }),
    )
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: 'Mark Workout done for today' }))
    await vi.waitFor(() => expect(call?.url).toContain('/entries/2026-10-14/increment'))
    expect(call?.body).toEqual({ delta: 1, note: null })
  })

  it('shows when a habit is already logged today', async () => {
    setup(todayData([{ ...workout, logged_today: 30 }]))
    expect(await screen.findByText('Logged today')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Mark Workout done for today' })).not.toBeInTheDocument()
  })

  it('completes the next checklist step', async () => {
    let body: unknown
    server.use(
      http.patch(api(`/goals/${visa.goal.id}/steps/step-1`), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ id: 'step-1', title: 'Collect documents', sort_order: 1, done_at: '2026-10-14T10:00:00Z', done: true })
      }),
    )
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: 'Complete step: Collect documents' }))
    await vi.waitFor(() => expect(body).toEqual({ done: true }))
  })

  it('opens quick log preselected for targets', async () => {
    const { user } = setup()
    server.use(http.get(api('/goals'), () => HttpResponse.json([visa.goal, workout.goal, applications.goal])))
    await user.click(await screen.findByRole('button', { name: 'Log progress for Apply to internships' }))
    const dialog = screen.getByRole('dialog', { name: 'Log progress' })
    expect(await within(dialog).findByLabelText('Goal')).toHaveValue(applications.goal.id)
  })

  it('adds 1 to a count habit in one tap and keeps Log for other amounts', async () => {
    let body: unknown
    server.use(
      http.post(api(`/goals/${water.goal.id}/entries/2026-10-14/increment`), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ entry_date: '2026-10-14', value: 4, note: null, progress: 0.5, progress_label: '4 / 8 today', target_reached: false })
      }),
    )
    const { user } = setup(todayData([water]))
    const row = (await screen.findAllByRole('listitem'))[0]
    expect(row).toHaveTextContent('3 today')
    await user.click(within(row).getByRole('button', { name: 'Add 1 to Drink water' }))
    await vi.waitFor(() => expect(body).toEqual({ delta: 1, note: null }))
    expect(within(row).getByRole('button', { name: 'Log progress for Drink water' })).toBeInTheDocument()
  })

  describe('on a phone', () => {
    beforeEach(() => mobileViewport())

    it('folds sort and group into a Filters sheet', async () => {
      const { user, requests } = setup()
      await screen.findByRole('list', { name: 'Prioritized goals' })
      expect(screen.queryByLabelText('Sort by')).not.toBeInTheDocument()
      await user.click(screen.getByRole('button', { name: 'Filters' }))
      const sheet = screen.getByRole('dialog', { name: 'Filter today' })
      await user.selectOptions(within(sheet).getByLabelText('Sort by'), 'deadline')
      await vi.waitFor(() => expect(requests.at(-1)?.get('sort')).toBe('deadline'))
      await user.selectOptions(within(sheet).getByLabelText('Group'), health.id)
      await vi.waitFor(() => expect(requests.at(-1)?.get('group_id')).toBe(health.id))
      await user.click(within(sheet).getByRole('button', { name: 'Done' }))
      expect(screen.getByRole('button', { name: 'Filters · 2' })).toBeInTheDocument()
    })

    it('gives row actions a 44 px tap target', async () => {
      setup()
      const done = await screen.findByRole('button', { name: 'Mark Workout done for today' })
      expect(done.className).toContain('min-h-11')
    })

    it('uses large rating chips for the check-in', async () => {
      setup()
      const mood = await screen.findByRole('group', { name: 'Mood' })
      expect(within(mood).getByText('3').className).toContain('size-11')
    })
  })

  it('offers installing the app once it can be installed', async () => {
    const stop = listenForInstallPrompt()
    window.dispatchEvent(Object.assign(new Event('beforeinstallprompt', { cancelable: true }), { prompt: vi.fn() }))
    setup()
    expect(await screen.findByRole('button', { name: 'Install' })).toBeInTheDocument()
    stop()
  })

  it('has a calm empty state that offers sample data', async () => {
    let created = false
    server.use(
      http.post(api('/demo'), () => {
        created = true
        return HttpResponse.json({ active: true }, { status: 201 })
      }),
    )
    const { user } = setup(todayData([]))
    expect(await screen.findByText('Nothing needs you right now')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to goals' })).toHaveAttribute('href', '/goals')
    await user.click(screen.getByRole('button', { name: 'Explore with sample data' }))
    await waitFor(() => expect(created).toBe(true))
  })

  it('shows an early insight with a link to all insights', async () => {
    server.use(
      http.get(api('/insights'), () =>
        HttpResponse.json({
          window_days: 90, logged_days: 3, checkin_days: 2, locked: [],
          insights: [{
            id: 'neglect:1', kind: 'neglect', severity: 2, severity_label: 'warning',
            title: 'Apply to internships: untouched for 12 days', detail: 'Nothing logged since Oct 02.',
            goal_ids: [], metric: null, evidence: { idle_days: 12 }, chart: null,
          }],
        }),
      ),
    )
    setup()
    const card = await screen.findByRole('region', { name: 'Early insight' })
    expect(within(card).getByText('Apply to internships: untouched for 12 days')).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: 'All insights' })).toHaveAttribute('href', '/insights')
  })

  it('says when sample data is on and removes it in one click', async () => {
    let removed = false
    server.use(
      http.get(api('/demo'), () => HttpResponse.json({ active: !removed })),
      http.delete(api('/demo'), () => {
        removed = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user } = setup()
    const banner = await screen.findByRole('region', { name: 'Sample data' })
    await user.click(within(banner).getByRole('button', { name: 'Remove sample data' }))
    await waitFor(() => expect(screen.queryByRole('region', { name: 'Sample data' })).not.toBeInTheDocument())
    expect(removed).toBe(true)
  })
})
