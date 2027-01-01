import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { FIXED_NOW, makeGoal, makeGroup, type Goal } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { QuickLogDialog } from './QuickLogDialog'

const internship = makeGroup({ name: 'Internship' })
const health = makeGroup({ name: 'Health' })
const apply = makeGoal({ group_id: internship.id, title: 'Apply to internships', unit: 'applications' })
const workout = makeGoal({ group_id: health.id, title: 'Workout', kind: 'habit', unit: 'minutes' })

function setup(goals: Goal[] = [apply, workout], onClose = vi.fn()) {
  mockSignedIn()
  server.use(
    http.get(api('/groups'), () => HttpResponse.json([internship, health])),
    http.get(api('/goals'), ({ request }) => {
      expect(new URL(request.url).searchParams.get('status')).toBe('active')
      return HttpResponse.json(goals)
    }),
  )
  const view = renderPage(<QuickLogDialog open onClose={onClose} />)
  return { ...view, onClose }
}

describe('QuickLogDialog', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(FIXED_NOW)
  })
  afterEach(() => vi.useRealTimers())

  it('offers active goals grouped by group', async () => {
    setup()
    const select = await screen.findByLabelText('Goal')
    const healthGroup = within(select).getByRole('group', { name: 'Health' })
    expect(within(healthGroup).getByRole('option', { name: 'Workout' })).toBeInTheDocument()
    expect(within(select).getByRole('group', { name: 'Internship' })).toBeInTheDocument()
  })

  it('focuses the goal picker once goals have loaded', async () => {
    setup()
    expect(await screen.findByLabelText('Goal')).toHaveFocus()
  })

  it('preselects the goal it was opened from', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/groups'), () => HttpResponse.json([internship, health])),
      http.get(api('/goals'), () => HttpResponse.json([apply, workout])),
    )
    renderPage(<QuickLogDialog open onClose={() => {}} defaultGoalId={workout.id} />)
    expect(await screen.findByLabelText('Goal')).toHaveValue(workout.id)
  })

  it('only offers (and logs to) goals whose group is visible', async () => {
    const archivedGoal = makeGoal({ title: 'Old course', group_id: 'archived-group' })
    let url = ''
    server.use(
      http.post(api('/goals/:id/entries/:day/increment'), ({ request }) => {
        url = request.url
        return HttpResponse.json({
          entry_date: '2026-10-14', value: 1, note: null,
          progress: 0, progress_label: '', target_reached: false,
        })
      }),
    )
    const { user, onClose } = setup([archivedGoal, apply])
    expect(await screen.findByLabelText('Goal')).toHaveValue(apply.id)
    expect(screen.queryByRole('option', { name: 'Old course' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Log progress' }))
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(url).toContain(`/goals/${apply.id}/`)
  })

  it('defaults to today and never allows the future', async () => {
    setup()
    const date = await screen.findByLabelText('Date')
    expect(date).toHaveValue('2026-10-14')
    expect(date).toHaveAttribute('max', '2026-10-14')
  })

  it('adds the amount to the chosen day and closes', async () => {
    let call: { url: string; body: unknown } | undefined
    server.use(
      http.post(api(`/goals/${workout.id}/entries/:day/increment`), async ({ request }) => {
        call = { url: request.url, body: await request.json() }
        return HttpResponse.json({
          entry_date: '2026-10-14', value: 45, note: null,
          progress: 0.25, progress_label: '1 / 4 this week', target_reached: false,
        })
      }),
    )
    const { user, onClose } = setup()
    await user.selectOptions(await screen.findByLabelText('Goal'), workout.id)
    expect(screen.getByText('minutes')).toBeInTheDocument()
    await user.clear(screen.getByLabelText('Amount'))
    await user.type(screen.getByLabelText('Amount'), '45')
    await user.type(screen.getByLabelText('Note'), 'Leg day')
    await user.click(screen.getByRole('button', { name: 'Log progress' }))
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(call?.url).toContain('/entries/2026-10-14/increment')
    expect(call?.body).toEqual({ delta: 45, note: 'Leg day' })
  })

  it('requires a positive amount', async () => {
    const { user } = setup()
    await screen.findByLabelText('Goal')
    await user.clear(screen.getByLabelText('Amount'))
    await user.type(screen.getByLabelText('Amount'), '0')
    await user.click(screen.getByRole('button', { name: 'Log progress' }))
    expect(await screen.findByText('Enter an amount above 0')).toBeInTheDocument()
  })

  it('shows server errors', async () => {
    server.use(
      http.post(api(`/goals/${apply.id}/entries/:day/increment`), () =>
        apiError(422, 'validation_error', 'Invalid request', [
          { loc: ['path', 'entry_date'], msg: "That's more than a year before this goal started" },
        ]),
      ),
    )
    const { user } = setup()
    await screen.findByLabelText('Goal')
    await user.click(screen.getByRole('button', { name: 'Log progress' }))
    expect(await screen.findByText("That's more than a year before this goal started")).toBeInTheDocument()
  })

  describe('remembers the last log', () => {
    const okIncrement = () =>
      server.use(
        http.post(api('/goals/:id/entries/:day/increment'), () =>
          HttpResponse.json({ entry_date: '2026-10-14', value: 1, note: null, progress: 0, progress_label: '', target_reached: false }),
        ),
      )

    it('reopens on the last goal with its last amount', async () => {
      okIncrement()
      const { user, onClose, unmount } = setup()
      await user.selectOptions(await screen.findByLabelText('Goal'), workout.id)
      await user.clear(screen.getByLabelText('Amount'))
      await user.type(screen.getByLabelText('Amount'), '30')
      await user.click(screen.getByRole('button', { name: 'Log progress' }))
      await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
      unmount()

      setup()
      expect(await screen.findByLabelText('Goal')).toHaveValue(workout.id)
      expect(screen.getByLabelText('Amount')).toHaveValue(30)
      // Only ids and numbers are kept, never titles or notes.
      expect(localStorage.getItem('wayfarer.quicklog')).not.toMatch(/Workout|Apply/)
    })

    it('uses the remembered amount of the goal it was opened from', async () => {
      localStorage.setItem('wayfarer.quicklog', JSON.stringify({ goalId: apply.id, amounts: { [workout.id]: 20 } }))
      mockSignedIn()
      server.use(
        http.get(api('/groups'), () => HttpResponse.json([internship, health])),
        http.get(api('/goals'), () => HttpResponse.json([apply, workout])),
      )
      renderPage(<QuickLogDialog open onClose={() => {}} defaultGoalId={workout.id} />)
      expect(await screen.findByLabelText('Goal')).toHaveValue(workout.id)
      expect(screen.getByLabelText('Amount')).toHaveValue(20)
    })

    it('falls back to the first goal when the remembered one is gone', async () => {
      localStorage.setItem('wayfarer.quicklog', JSON.stringify({ goalId: 'deleted-goal', amounts: {} }))
      setup()
      expect(await screen.findByLabelText('Goal')).toHaveValue(apply.id)
      expect(screen.getByLabelText('Amount')).toHaveValue(1)
    })

    it('ignores unreadable storage', async () => {
      localStorage.setItem('wayfarer.quicklog', '{not json')
      setup()
      expect(await screen.findByLabelText('Goal')).toHaveValue(apply.id)
    })
  })

  it('explains what to do without any active goals', async () => {
    setup([])
    expect(await screen.findByText(/no active goals yet/i)).toBeInTheDocument()
  })
})
