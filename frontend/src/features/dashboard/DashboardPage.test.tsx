import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import type { Schemas } from '@/api/client'
import { makeGoal, makeGroup } from '@/test/fixtures'
import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { DashboardPage } from './DashboardPage'

type Dashboard = Schemas['DashboardOut']

const health = makeGroup({ name: 'Health', avg_progress: 0.4 })
const apps = makeGoal({ title: 'Apply to internships', kind: 'target', deadline: '2026-10-30' })
const visa = makeGoal({ title: 'Get my visa done', kind: 'milestone', deadline: '2026-10-20' })
const run = makeGoal({ title: 'Run', kind: 'habit' })

const day = (d: string, count = 1) => ({ date: d, count, value: 0.1 * count })
const checkin = (d: string, mood: number | null) => ({
  date: d, mood, energy: null, stress: null, productivity: null, sleep_hours: 7,
  mood_avg: mood, energy_avg: null, stress_avg: null, productivity_avg: null, sleep_hours_avg: 7,
})

function dashboard(over: Partial<Dashboard> = {}): Dashboard {
  return {
    window_days: 90,
    summary: {
      active_goals: 3, on_track_pct: 0.5, habit_rate: 0.68, habit_rate_delta: 0.12,
      checkin_streak: 9, entries_logged: 120, goals_completed: 2,
      best_streak: { goal_id: run.id, title: 'Run', length: 3, unit: 'week' },
    },
    activity: [day('2026-10-12', 2), day('2026-10-13', 0), day('2026-10-14', 3)],
    habits: [{ goal_id: run.id, title: 'Run', cadence: 'weekly', target: 3, periods: [
      { start: '2026-10-05', end: '2026-10-11', done: 3, met: true, partial: false },
    ] }],
    weekday: [1, 0.9, 0.8, 0.8, 0.1, 0.5, 0.6],
    correlations: { labels: ['Run', 'Mood'], matrix: [[1, 0.4], [0.4, 1]], n: [[60, 60], [60, 60]] },
    checkins: [checkin('2026-10-13', 3), checkin('2026-10-14', 4)],
    ...over,
  }
}

function setup(data: Dashboard = dashboard()) {
  mockSignedIn()
  const requests: string[] = []
  server.use(
    http.get(api('/dashboard'), ({ request }) => {
      requests.push(new URL(request.url).search)
      return HttpResponse.json(data)
    }),
    http.get(api('/groups'), () => HttpResponse.json([health])),
    http.get(api('/goals'), () => HttpResponse.json([apps, visa, run])),
    http.get(api('/dashboard/burnup/:id'), ({ params }) => {
      requests.push(`burnup:${params.id}`)
      return HttpResponse.json({
        goal_id: params.id, kind: 'target', unit: 'applications', target: 30, deadline: '2026-10-30',
        points: [{ date: '2026-10-14', actual: 12, ideal: 15 }],
      })
    }),
  )
  return { ...renderPage(<DashboardPage />, '/dashboard'), requests }
}

describe('DashboardPage', () => {
  it('shows the headline numbers', async () => {
    setup()
    expect(await screen.findByText('68%')).toBeInTheDocument()
    expect(screen.getByText('▲ 12 pts')).toBeInTheDocument()
    expect(within(screen.getByRole('group', { name: 'On track' })).getByText('50%')).toBeInTheDocument()
    expect(screen.getByText('9 days')).toBeInTheDocument()
    expect(screen.getByText('Best streak: Run, 3 weeks')).toBeInTheDocument()
  })

  it('draws every chart with a caption', async () => {
    setup()
    await screen.findByText('68%')
    for (const title of ['Activity', 'Progress vs pace', 'Habits by period', 'Habits by weekday', 'How things move together', 'Mood, energy, stress & productivity', 'Sleep', 'Groups']) {
      expect(screen.getByRole('figure', { name: new RegExp(title.replace(/[&,]/g, '.')) })).toBeInTheDocument()
    }
    expect(screen.getAllByRole('img', { name: /^Oct/ })).toHaveLength(3)
  })

  it('re-queries for another window or group', async () => {
    const { user, requests } = setup()
    await screen.findByText('68%')
    expect(requests).toContain('?days=90')
    await user.selectOptions(screen.getByLabelText('Window'), '365')
    await vi.waitFor(() => expect(requests).toContain('?days=365'))
    await user.selectOptions(screen.getByLabelText('Group'), health.id)
    await vi.waitFor(() => expect(requests.some((r) => r.includes(`group_id=${health.id}`))).toBe(true))
  })

  it('charts the soonest-deadline goal and lets you switch', async () => {
    const { user, requests } = setup()
    const figure = await screen.findByRole('figure', { name: /Progress vs pace/ })
    await vi.waitFor(() => expect(requests).toContain(`burnup:${visa.id}`))
    const picker = within(figure).getByLabelText('Goal')
    expect(within(picker).queryByRole('option', { name: 'Run' })).not.toBeInTheDocument()
    await user.selectOptions(picker, apps.id)
    await vi.waitFor(() => expect(requests).toContain(`burnup:${apps.id}`))
  })

  it('explains empty charts', async () => {
    setup(dashboard({ habits: [], weekday: null, correlations: { labels: [], matrix: [], n: [] }, checkins: [checkin('2026-10-14', null)] }))
    expect(await screen.findByText('No habits in this view yet.')).toBeInTheDocument()
    expect(screen.getByText('Not enough habit history yet.')).toBeInTheDocument()
    expect(screen.getByText(/log a few habits and check-ins/i)).toBeInTheDocument()
    expect(screen.getByText('Check in for a few days to see trends.')).toBeInTheDocument()
  })

  it('points a new account to its next step instead of empty charts', async () => {
    setup(
      dashboard({
        summary: {
          active_goals: 0, on_track_pct: null, habit_rate: null, habit_rate_delta: null,
          checkin_streak: 0, entries_logged: 0, goals_completed: 0, best_streak: null,
        },
        activity: [], habits: [], checkins: [],
      }),
    )
    expect(await screen.findByText('Nothing to chart yet')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Explore with sample data' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to goals' })).toHaveAttribute('href', '/goals')
  })
})
