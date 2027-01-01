import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, mockSignedIn, server, testUser } from '@/test/server'
import { Landing, renderRoutes } from '@/test/utils'

import { WelcomePage } from './WelcomePage'

const TEMPLATES = [
  { id: 'sleep-better', area: 'health', title: 'Sleep better', summary: 'A steady bedtime.', goal_count: 3, habit_count: 2 },
  { id: 'half-marathon', area: 'health', title: 'Run a half marathon', summary: 'Twelve weeks.', goal_count: 4, habit_count: 1 },
  { id: 'learn-a-language', area: 'learning', title: 'Learn a language', summary: 'Daily practice.', goal_count: 3, habit_count: 1 },
  { id: 'ship-side-project', area: 'career', title: 'Ship a side project', summary: 'From idea to launch.', goal_count: 4, habit_count: 1 },
]
const BEDTIME = { id: 'g-bed', title: 'In bed by 23:00', kind: 'habit', unit: null }

function setup(user = testUser) {
  mockSignedIn({ ...user, onboarded: false })
  const completed: unknown[] = []
  const logged: string[] = []
  let skipped = false
  server.use(
    http.get(api('/onboarding/templates'), () => HttpResponse.json(TEMPLATES)),
    http.post(api('/onboarding/complete'), async ({ request }) => {
      completed.push(await request.json())
      return HttpResponse.json({ created_goal_ids: ['g-bed'], first_log: [BEDTIME] })
    }),
    http.post(api('/onboarding/skip'), () => {
      skipped = true
      return new HttpResponse(null, { status: 204 })
    }),
    http.post(api('/goals/:id/entries/:day/increment'), ({ params }) => {
      logged.push(String(params.id))
      return HttpResponse.json({ entry_date: '2026-10-14', value: 1, note: null, progress: 1, progress_label: 'done', target_reached: false })
    }),
  )
  const view = renderRoutes(
    [
      { path: '/welcome', element: <WelcomePage /> },
      { path: '/today', element: <Landing name="today" /> },
    ],
    '/welcome',
  )
  return { ...view, completed, logged, wasSkipped: () => skipped }
}

describe('WelcomePage', () => {
  it('walks from focus areas to a first log, then Today', async () => {
    const { user, completed, logged } = setup()

    // 1. Focus areas
    expect(await screen.findByRole('heading', { name: 'What do you want to work on?' })).toBeInTheDocument()
    const next = screen.getByRole('button', { name: 'Continue' })
    expect(next).toBeDisabled()
    await user.click(screen.getByRole('checkbox', { name: /Health/ }))
    await user.click(next)

    // 2. Templates for those areas only
    expect(await screen.findByRole('heading', { name: 'Start from a template' })).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: /Sleep better/ })).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: /Run a half marathon/ })).toBeInTheDocument()
    expect(screen.queryByRole('checkbox', { name: /Learn a language/ })).not.toBeInTheDocument()
    await user.click(screen.getByRole('checkbox', { name: /Sleep better/ }))
    await user.click(screen.getByRole('button', { name: 'Continue' }))

    // 3. Check-in reminder
    expect(await screen.findByRole('heading', { name: 'A daily check-in' })).toBeInTheDocument()
    expect(screen.getByLabelText('Check-in time')).toHaveValue('21:00')
    await user.click(screen.getByRole('checkbox', { name: 'Email me a reminder' }))
    await user.click(screen.getByRole('button', { name: 'Finish setup' }))

    await waitFor(() => expect(completed).toHaveLength(1))
    expect(completed[0]).toEqual({
      areas: ['health'],
      templates: ['sleep-better'],
      sample_data: false,
      checkin_time: '21:00',
      email_reminder: true,
    })

    // 4. First log
    expect(await screen.findByRole('heading', { name: 'Log your first step' })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Add 1 to In bed by 23:00' }))
    await waitFor(() => expect(logged).toEqual(['g-bed']))
    expect(await screen.findByText('Logged. Nice start.')).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Go to Today' }))
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
  })

  it('allows at most three focus areas', async () => {
    const { user } = setup()
    for (const name of [/Health/, /Learning/, /Career/]) {
      await user.click(await screen.findByRole('checkbox', { name }))
    }
    expect(screen.getByRole('checkbox', { name: /Mind/ })).toBeDisabled()
    expect(screen.getByText('Pick up to 3.')).toBeInTheDocument()
  })

  it('can start blank or with sample data instead of templates', async () => {
    const { user, completed } = setup()
    await user.click(await screen.findByRole('checkbox', { name: /Learning/ }))
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    await user.click(await screen.findByRole('checkbox', { name: /Add sample data to explore/ }))
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    await user.clear(await screen.findByLabelText('Check-in time'))
    await user.click(screen.getByRole('button', { name: 'Finish setup' }))
    await waitFor(() => expect(completed).toHaveLength(1))
    expect(completed[0]).toMatchObject({ templates: [], sample_data: true, checkin_time: null })
  })

  it('cannot email reminders before the address is confirmed', async () => {
    const { user } = setup({ ...testUser, email_verified: false })
    await user.click(await screen.findByRole('checkbox', { name: /Health/ }))
    await user.click(screen.getByRole('button', { name: 'Continue' }))
    await user.click(await screen.findByRole('button', { name: 'Continue' }))
    const email = await screen.findByRole('checkbox', { name: 'Email me a reminder' })
    expect(email).toBeDisabled()
    expect(screen.getByText(/confirm your email/i)).toBeInTheDocument()
  })

  it('can be skipped', async () => {
    const { user, wasSkipped } = setup()
    const header = await screen.findByRole('banner')
    await user.click(within(header).getByRole('button', { name: 'Skip for now' }))
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
    expect(wasSkipped()).toBe(true)
  })
})
