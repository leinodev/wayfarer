import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { makeGroup, makeInsight, type InsightOut } from '@/test/fixtures'
import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { InsightsPage } from './InsightsPage'

const health = makeGroup({ name: 'Health' })
const GOAL = '00000000-0000-4000-8000-0000000000aa'

const gap = makeInsight({
  id: 'gap:x:current',
  kind: 'gap',
  severity: 4,
  severity_label: 'critical',
  title: '9 days without Workout',
  goal_ids: [GOAL],
  chart: { type: 'bars', labels: ['a', 'b', 'c'], values: [2, 0, 0], target: 2 },
})
const streak = makeInsight({ id: 'streak:x', kind: 'streak', severity: 2, severity_label: 'positive', title: '12-day streak on Meditate' })
const driver = makeInsight({
  id: 'driver:habit:x:checkin:productivity:1',
  kind: 'driver',
  severity: 2,
  severity_label: 'positive',
  title: 'Workout is followed by higher productivity the next day',
  detail: 'The day after you log Workout, your productivity averages 3.9 vs 3.1 (+0.8) the next day.',
  metric: 'productivity',
  evidence: { n: 74, effect: 0.8, p: 0.004, q: 0.03, lag: 1, test: 'mann-whitney', driver: 'habit:x', outcome: 'checkin:productivity' },
})
const weekday = makeInsight({
  id: 'weekday:x:skip',
  kind: 'weekday',
  severity: 1,
  severity_label: 'info',
  title: 'Your most productive day is Tuesday',
  chart: { type: 'weekday', labels: ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'], values: [3, 4.5, 3, 3, 2.8, 3, 3] },
})

const LOCKED = [
  { kind: 'correlation', title: 'What moves your mood and output', reason: 'Correlations need 14 check-ins; you have 2.', needed: 14, have: 2, unlocks_in_days: 12 },
  { kind: 'weekday', title: 'Your best and worst weekdays', reason: 'Weekday patterns need 28 logged days; you have 3.', needed: 28, have: 3, unlocks_in_days: 25 },
]

function setup(
  insights: InsightOut[] = [gap, streak, driver, weekday],
  counts = { logged_days: 60, checkin_days: 41 },
  locked: unknown[] = [],
  historyLimit: number | null = null,
) {
  mockSignedIn()
  const requests: URLSearchParams[] = []
  server.use(
    http.get(api('/insights'), ({ request }) => {
      requests.push(new URL(request.url).searchParams)
      return HttpResponse.json({ window_days: historyLimit ?? 90, ...counts, insights, locked, history_limit_days: historyLimit })
    }),
    http.get(api('/groups'), () => HttpResponse.json([health])),
  )
  return { ...renderPage(<InsightsPage />, '/insights', [{ path: '/goals/:id', element: <p>goal page</p> }]), requests }
}

describe('InsightsPage', () => {
  it('groups insights by what they ask of you', async () => {
    setup()
    const attention = await screen.findByRole('region', { name: 'Needs attention' })
    expect(within(attention).getByRole('heading', { name: '9 days without Workout' })).toBeInTheDocument()
    const wins = screen.getByRole('region', { name: 'Wins' })
    expect(within(wins).getAllByRole('article').map((a) => within(a).getByRole('heading').textContent)).toEqual([
      '12-day streak on Meditate',
      'Workout is followed by higher productivity the next day',
    ])
    expect(screen.getByRole('region', { name: 'Patterns' })).toHaveTextContent('Your most productive day is Tuesday')
  })

  it('labels each card in words, not just colour', async () => {
    setup()
    const card = (await screen.findByRole('heading', { name: '9 days without Workout' })).closest('article')!
    expect(card).toHaveTextContent('Gap')
    expect(card).toHaveTextContent('Critical')
    expect(within(card).getByRole('img', { name: /last 3 periods/i })).toBeInTheDocument()
  })

  it('shows the evidence behind a claim on request', async () => {
    const { user } = setup()
    const heading = await screen.findByRole('heading', { name: /followed by higher productivity/ })
    const card = heading.closest('article')!
    const toggle = within(card).getByRole('button', { name: 'Evidence' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    const evidence = within(card).getByRole('definition', { name: 'Days compared' })
    expect(evidence).toHaveTextContent('74')
    expect(within(card).getByRole('definition', { name: 'False-discovery q' })).toHaveTextContent('0.03')
    expect(within(card).getByRole('definition', { name: 'Timing' })).toHaveTextContent('Next day')
    expect(card).not.toHaveTextContent('habit:x')
  })

  it('links goal insights to their goal', async () => {
    const { user } = setup()
    const card = (await screen.findByRole('heading', { name: '9 days without Workout' })).closest('article')!
    await user.click(within(card).getByRole('link', { name: 'Open goal' }))
    expect(await screen.findByText('goal page')).toBeInTheDocument()
  })

  it('re-queries for a different window or group', async () => {
    const { user, requests } = setup()
    await screen.findByRole('region', { name: 'Needs attention' })
    expect(requests[0].get('days')).toBe('90')
    await user.selectOptions(screen.getByLabelText('Window'), '180')
    await vi.waitFor(() => expect(requests.at(-1)?.get('days')).toBe('180'))
    await user.selectOptions(screen.getByLabelText('Group'), health.id)
    await vi.waitFor(() => expect(requests.at(-1)?.get('group_id')).toBe(health.id))
  })

  it('is honest about what the numbers mean', async () => {
    setup()
    expect(await screen.findByText(/Associations, not causes/)).toHaveTextContent(
      '60 days with logged progress and 41 check-ins',
    )
  })

  it('explains how insights unlock', async () => {
    setup([], { logged_days: 3, checkin_days: 2 })
    expect(await screen.findByText('Insights unlock as you log')).toBeInTheDocument()
    expect(screen.getByText(/3 logged days and 2 check-ins so far/)).toBeInTheDocument()
  })

  it('says which insights are still locked, when they unlock and why', async () => {
    setup([gap], { logged_days: 3, checkin_days: 2 }, LOCKED)
    const soon = await screen.findByRole('region', { name: 'Coming soon' })
    expect(within(soon).getByText('What moves your mood and output')).toBeInTheDocument()
    expect(within(soon).getByText('Unlocks in 12 days')).toBeInTheDocument()
    expect(within(soon).getByText('Correlations need 14 check-ins; you have 2.')).toBeInTheDocument()
    expect(within(soon).getByText('Unlocks in 25 days')).toBeInTheDocument()
  })

  it('says when the Free plan shortens the history and offers Plus', async () => {
    const { user } = setup(undefined, undefined, [], 30)
    const note = await screen.findByRole('region', { name: 'Free plan' })
    expect(note).toHaveTextContent('The Free plan analyzes your last 30 days.')
    await user.click(within(note).getByRole('button', { name: 'Upgrade' }))
    expect(await screen.findByRole('dialog', { name: 'Upgrade to Plus' })).toBeInTheDocument()
  })

  it('offers sample data while there is nothing to show', async () => {
    setup([], { logged_days: 0, checkin_days: 0 }, LOCKED)
    expect(await screen.findByText('Insights unlock as you log')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Explore with sample data' })).toBeInTheDocument()
  })
})
