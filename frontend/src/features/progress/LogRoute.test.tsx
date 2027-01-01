import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { FIXED_NOW, makeGoal, makeGroup } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { Landing, renderRoutes } from '@/test/utils'

import { LogRoute } from './LogRoute'

const health = makeGroup({ name: 'Health' })
const read = makeGoal({ group_id: health.id, title: 'Read' })
const workout = makeGoal({ group_id: health.id, title: 'Workout', kind: 'habit' })

function setup(path: string) {
  mockSignedIn()
  server.use(
    http.get(api('/today'), () =>
      HttpResponse.json({ date: '2026-10-14', checkin: null, items: [], summary: { urgent: 0, habits_due: 0, habits_done: 0 } }),
    ),
    http.get(api('/groups'), () => HttpResponse.json([health])),
    http.get(api('/goals'), () => HttpResponse.json([read, workout])),
    http.get(api('/checkins/:day'), () => apiError(404, 'not_found', 'none')),
  )
  return renderRoutes(
    [
      { path: '/log', element: <LogRoute /> },
      { path: '/today', element: <Landing name="today" /> },
    ],
    path,
  )
}

describe('LogRoute (/log, opened from the home-screen shortcut and notifications)', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(FIXED_NOW)
  })
  afterEach(() => vi.useRealTimers())

  it('opens the quick log on the goal named in the link', async () => {
    setup(`/log?goal=${workout.id}`)
    const dialog = await screen.findByRole('dialog', { name: 'Log progress' })
    expect(await within(dialog).findByLabelText('Goal')).toHaveValue(workout.id)
  })

  it('opens on the default goal without a goal in the link', async () => {
    setup('/log')
    const dialog = await screen.findByRole('dialog', { name: 'Log progress' })
    expect(await within(dialog).findByLabelText('Goal')).toHaveValue(read.id)
  })

  it('goes to Today when closed', async () => {
    const { user } = setup('/log')
    const dialog = await screen.findByRole('dialog', { name: 'Log progress' })
    await within(dialog).findByLabelText('Goal')
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(await screen.findByText('landed on today')).toBeInTheDocument()
  })
})
