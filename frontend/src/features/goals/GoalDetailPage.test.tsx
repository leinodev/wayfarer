import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'

import {
  makeArtefact,
  makeArtefactSummary,
  makeGoal,
  makeGoalDetail,
  makeGraph,
  makeGroup,
  makeInsight,
  makeLink,
  makeNode,
  makeRef,
  makeStep,
  type ArtefactSummary,
  type Goal,
  type GoalDetail,
} from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { Landing, renderRoutes } from '@/test/utils'

import { GoalDetailPage } from './GoalDetailPage'

const group = makeGroup({ name: 'Internship' })
const career = makeGroup({ name: 'Career', color: 'sky' })

function setup(goal: GoalDetail, goals: Goal[] = [goal], artefacts: ArtefactSummary[] = []) {
  mockSignedIn()
  server.use(
    http.get(api('/groups'), () => HttpResponse.json([group, career])),
    http.get(api('/goals'), () => HttpResponse.json(goals)),
    http.get(api('/graph'), () => HttpResponse.json(makeGraph())),
    http.get(api('/artefacts'), () => HttpResponse.json(artefacts)),
    http.get(api(`/goals/${goal.id}`), () => HttpResponse.json(goal)),
    http.get(api(`/goals/${goal.id}/entries`), () => HttpResponse.json([])),
    http.get(api('/insights'), () =>
      HttpResponse.json({ window_days: 90, logged_days: 0, checkin_days: 0, insights: [] }),
    ),
    http.get(api('/dashboard/burnup/:id'), ({ params }) =>
      HttpResponse.json({ goal_id: params.id, kind: goal.kind, unit: null, target: 10, deadline: null, points: [] }),
    ),
  )
  return renderRoutes(
    [
      { path: '/goals/:goalId', element: <GoalDetailPage /> },
      { path: '/goals', element: <Landing name="goals" /> },
      { path: '/artefacts/:artefactId', element: <Landing name="artefact" /> },
    ],
    `/goals/${goal.id}`,
  )
}

describe('GoalDetailPage', () => {
  it('shows the goal, its why and how it is pacing', async () => {
    setup(
      makeGoalDetail({
        group_id: group.id,
        title: 'Apply to internships',
        why: 'Land a summer role',
        priority: 1,
        deadline: '2026-12-01',
        progress: 0.4,
        progress_label: '12 / 30 applications',
        expected_progress: 0.5,
      }),
    )
    expect(await screen.findByRole('heading', { name: 'Apply to internships' })).toBeInTheDocument()
    expect(await screen.findByText('Internship')).toBeInTheDocument() // from the groups query
    expect(screen.getByText('Land a summer role')).toBeInTheDocument()
    expect(screen.getByText('Critical')).toBeInTheDocument()
    expect(screen.getByText('12 / 30 applications')).toBeInTheDocument()
    expect(screen.getByText('Expected 50% by now · you are at 40%')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Dec 1, 2026' })).toHaveAttribute(
      'href',
      '/calendar?view=timeline&date=2026-12-01',
    )
  })

  it('hides the pace line when nothing is expected yet', async () => {
    setup(makeGoalDetail({ group_id: group.id, title: 'Fresh goal', expected_progress: 0 }))
    await screen.findByRole('heading', { name: 'Fresh goal' })
    expect(screen.queryByText(/Expected/)).not.toBeInTheDocument()
  })

  it('checks off a step', async () => {
    const step = makeStep({ title: 'Book appointment' })
    let goal = makeGoalDetail({ kind: 'milestone', group_id: group.id, steps: [step] })
    let patched: unknown
    const { user } = setup(goal)
    server.use(
      http.patch(api(`/goals/${goal.id}/steps/${step.id}`), async ({ request }) => {
        patched = await request.json()
        const done = { ...step, done: true, done_at: '2026-10-14T09:00:00Z' }
        goal = { ...goal, steps: [done], progress_label: '1 / 1 steps' }
        return HttpResponse.json(done)
      }),
      http.get(api(`/goals/${goal.id}`), () => HttpResponse.json(goal)),
    )
    await user.click(await screen.findByRole('checkbox', { name: 'Book appointment' }))
    expect(patched).toEqual({ done: true })
    expect(await screen.findByRole('checkbox', { name: 'Book appointment' })).toBeChecked()
  })

  it('adds a step', async () => {
    const goal = makeGoalDetail({ kind: 'milestone', group_id: group.id })
    let body: unknown
    server.use(
      http.post(api(`/goals/${goal.id}/steps`), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json(makeStep({ title: 'Pay fee' }), { status: 201 })
      }),
    )
    const { user } = setup(goal)
    await user.type(await screen.findByLabelText('New step'), 'Pay fee{Enter}')
    await screen.findByLabelText('New step')
    expect(body).toEqual({ title: 'Pay fee' })
  })

  it('marks the goal complete', async () => {
    const goal = makeGoalDetail({ group_id: group.id })
    let body: unknown
    server.use(
      http.patch(api(`/goals/${goal.id}`), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ ...goal, status: 'completed' })
      }),
    )
    const { user } = setup(goal)
    await user.click(await screen.findByRole('button', { name: 'Mark complete' }))
    expect(body).toEqual({ status: 'completed' })
  })

  it('deletes the goal after confirmation and returns to the list', async () => {
    const goal = makeGoalDetail({ group_id: group.id, title: 'Old goal' })
    server.use(http.delete(api(`/goals/${goal.id}`), () => new HttpResponse(null, { status: 204 })))
    const { user } = setup(goal)
    await user.click(await screen.findByRole('button', { name: 'Delete goal' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete Old goal?' })
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))
    expect(await screen.findByText('landed on goals')).toBeInTheDocument()
  })

  it('opens the edit form', async () => {
    const goal = makeGoalDetail({ group_id: group.id, title: 'Apply' })
    const { user } = setup(goal)
    await user.click(await screen.findByRole('button', { name: 'Edit' }))
    const dialog = screen.getByRole('dialog', { name: 'Edit goal' })
    expect(within(dialog).getByLabelText('Title')).toHaveValue('Apply')
  })

  it("shows the goal's own insights", async () => {
    const goal = makeGoalDetail({ group_id: group.id, title: 'Workout' })
    let goalParam: string | null = null
    setup(goal)
    server.use(
      http.get(api('/insights'), ({ request }) => {
        goalParam = new URL(request.url).searchParams.get('goal_id')
        return HttpResponse.json({
          window_days: 90, logged_days: 30, checkin_days: 10,
          insights: [makeInsight({ title: '5-day streak on Workout', goal_ids: [goal.id] })],
        })
      }),
    )
    expect(await screen.findByRole('heading', { name: '5-day streak on Workout' })).toBeInTheDocument()
    expect(goalParam).toBe(goal.id)
  })

  it('charts progress against pace for targets', async () => {
    setup(makeGoalDetail({ group_id: group.id, title: 'Apply', kind: 'target' }))
    expect(await screen.findByRole('figure', { name: /Progress vs pace/ })).toBeInTheDocument()
  })

  it('handles a missing goal', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/groups'), () => HttpResponse.json([])),
      http.get(api('/goals/missing'), () => apiError(404, 'not_found', 'Goal not found')),
    )
    renderRoutes([{ path: '/goals/:goalId', element: <GoalDetailPage /> }], '/goals/missing')
    expect(await screen.findByText('Goal not found')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to goals' })).toHaveAttribute('href', '/goals')
  })

  describe('subtasks', () => {
    it('shows where the goal sits: group, then each ancestor', async () => {
      const root = makeRef({ title: 'Finish the ML course', group_id: group.id })
      const parent = makeRef({ title: 'Build a portfolio', group_id: group.id })
      setup(makeGoalDetail({ group_id: group.id, title: 'Deploy', ancestors: [root, parent] }))
      const crumbs = await screen.findByRole('navigation', { name: 'Breadcrumb' })
      expect(await within(crumbs).findByRole('link', { name: 'Internship' })).toHaveAttribute(
        'href',
        `/goals?group=${group.id}`,
      )
      expect(within(crumbs).getByRole('link', { name: 'Finish the ML course' })).toHaveAttribute(
        'href',
        `/goals/${root.id}`,
      )
      expect(within(crumbs).getByRole('link', { name: 'Build a portfolio' })).toBeInTheDocument()
    })

    it('lists subtasks and adds one under this goal', async () => {
      const child = makeGoal({ group_id: group.id, title: 'Polish CV' })
      const goal = makeGoalDetail({ group_id: group.id, title: 'Apply', children: [child] })
      let body: Record<string, unknown> | undefined
      server.use(
        http.post(api('/goals'), async ({ request }) => {
          body = (await request.json()) as Record<string, unknown>
          return HttpResponse.json(makeGoalDetail({ group_id: group.id }), { status: 201 })
        }),
      )
      const { user } = setup(goal, [goal, child])
      const card = (await screen.findByRole('heading', { name: /Subtasks/ })).closest('section') as HTMLElement
      expect(within(card).getByRole('link', { name: /^Polish CV/ })).toBeInTheDocument()

      await user.click(within(card).getByRole('button', { name: 'Add subtask' }))
      const dialog = screen.getByRole('dialog', { name: 'New subtask' })
      expect(await within(dialog).findByLabelText('Parent goal')).toHaveValue(goal.id)
      await user.type(within(dialog).getByLabelText('Title'), 'Write cover letter')
      await user.type(within(dialog).getByLabelText('Target amount'), '3')
      await user.click(within(dialog).getByRole('button', { name: 'Create goal' }))
      await waitFor(() => expect(body).toMatchObject({ parent_goal_id: goal.id, group_id: group.id }))
    })

    it('says where subtasks go when the goal is deleted', async () => {
      const parent = makeRef({ title: 'Land the internship', group_id: group.id })
      const goal = makeGoalDetail({
        group_id: group.id,
        title: 'Apply',
        ancestors: [parent],
        children: [makeGoal({ group_id: group.id }), makeGoal({ group_id: group.id })],
      })
      const { user } = setup(goal)
      await user.click(await screen.findByRole('button', { name: 'Delete goal' }))
      const dialog = screen.getByRole('dialog', { name: 'Delete Apply?' })
      expect(within(dialog).getByText(/Its 2 subtasks will move up to Land the internship\./)).toBeInTheDocument()
    })
  })

  describe('connections', () => {
    it('phrases each link from this goal and removes one', async () => {
      const apply = makeRef({ title: 'Apply to internships', group_id: career.id })
      const visa = makeRef({ title: 'Get my visa done', group_id: group.id })
      const outgoing = makeLink({ kind: 'supports', direction: 'outgoing', goal: apply })
      const incoming = makeLink({ kind: 'blocks', direction: 'incoming', goal: visa })
      const goal = makeGoalDetail({ group_id: group.id, title: 'Portfolio', links: [outgoing, incoming] })
      let deleted = ''
      server.use(
        http.delete(api(`/goals/${goal.id}/links/:linkId`), ({ params }) => {
          deleted = params.linkId as string
          return new HttpResponse(null, { status: 204 })
        }),
      )
      const { user } = setup(goal)
      const card = (await screen.findByRole('heading', { name: /Connections/ })).closest('section') as HTMLElement
      const rows = within(card).getAllByRole('listitem')
      expect(rows[0]).toHaveTextContent('supports')
      expect(rows[0]).toHaveTextContent('Apply to internships')
      expect(rows[1]).toHaveTextContent('is blocked by')
      expect(within(card).getByRole('link', { name: 'Apply to internships' })).toHaveAttribute('href', `/goals/${apply.id}`)

      await user.click(within(card).getByRole('button', { name: 'Remove link to Get my visa done' }))
      await waitFor(() => expect(deleted).toBe(incoming.id))
    })

    it('links a goal from another group', async () => {
      const goal = makeGoalDetail({ group_id: group.id, title: 'Portfolio' })
      const apply = makeGoal({ group_id: career.id, title: 'Apply to internships' })
      const sibling = makeGoal({ group_id: group.id, title: 'Read handbook' })
      let body: unknown
      server.use(
        http.post(api(`/goals/${goal.id}/links`), async ({ request }) => {
          body = await request.json()
          return HttpResponse.json(makeLink(), { status: 201 })
        }),
      )
      const { user } = setup(goal, [goal, apply, sibling])
      await user.click(await screen.findByRole('button', { name: 'Link a goal' }))
      const dialog = screen.getByRole('dialog', { name: 'Link a goal' })
      const select = await within(dialog).findByLabelText('Goal')
      const labels = Array.from(select.querySelectorAll('optgroup')).map((g) => g.label)
      expect(labels).toEqual(['Internship', 'Career'])
      expect(within(select).queryByRole('option', { name: 'Portfolio' })).not.toBeInTheDocument()

      await user.click(within(dialog).getByRole('radio', { name: 'Supports' }))
      await user.selectOptions(select, apply.id)
      expect(within(dialog).getByText('Portfolio supports Apply to internships')).toBeInTheDocument()
      await user.click(within(dialog).getByRole('button', { name: 'Link goal' }))
      await waitFor(() => expect(body).toEqual({ target_goal_id: apply.id, kind: 'supports' }))
      await waitFor(() => expect(screen.queryByRole('dialog')).not.toBeInTheDocument())
    })

    it('shows why a link was refused', async () => {
      const goal = makeGoalDetail({ group_id: group.id, title: 'Flight' })
      const visa = makeGoal({ group_id: group.id, title: 'Visa' })
      server.use(
        http.post(api(`/goals/${goal.id}/links`), () =>
          apiError(422, 'validation_error', 'Invalid link', [
            { loc: ['body', 'kind'], msg: 'Visa already blocks this goal', type: 'value_error' },
          ]),
        ),
      )
      const { user } = setup(goal, [goal, visa])
      await user.click(await screen.findByRole('button', { name: 'Link a goal' }))
      const dialog = screen.getByRole('dialog', { name: 'Link a goal' })
      await user.click(within(dialog).getByRole('radio', { name: 'Blocks' }))
      await user.selectOptions(await within(dialog).findByLabelText('Goal'), visa.id)
      await user.click(within(dialog).getByRole('button', { name: 'Link goal' }))
      expect(await within(dialog).findByText('Visa already blocks this goal')).toBeInTheDocument()
    })
  })

  describe('local graph', () => {
    it("shows the goal's neighbourhood and opens the full graph on it", async () => {
      const goal = makeGoalDetail({ group_id: group.id, title: 'Portfolio' })
      const neighbour = makeNode({ id: 'apply', label: 'Apply to internships', group_id: career.id })
      const far = makeNode({ id: 'far', label: 'Far away', group_id: career.id })
      setup(goal)
      server.use(
        http.get(api('/graph'), () =>
          HttpResponse.json(
            makeGraph({
              nodes: [makeNode({ id: goal.id, label: 'Portfolio', group_id: group.id }), neighbour, far],
              edges: [
                { id: 'l1', source: goal.id, target: 'apply', type: 'supports', directed: true, via: null },
                { id: 'l2', source: 'apply', target: 'far', type: 'related', directed: false, via: null },
              ],
            }),
          ),
        ),
      )
      const card = (await screen.findByRole('heading', { name: 'Local graph' })).closest('section') as HTMLElement
      expect(await within(card).findByRole('link', { name: /^Goal: Apply to internships/ })).toBeInTheDocument()
      expect(within(card).queryByRole('link', { name: /^Goal: Far away/ })).not.toBeInTheDocument()
      expect(within(card).getByRole('link', { name: /^Goal: Portfolio/ })).toHaveAttribute('aria-current', 'true')
      expect(within(card).getByRole('link', { name: 'Open in graph' })).toHaveAttribute('href', `/graph?focus=${goal.id}`)
    })

    it('can show the goal\'s artefacts in its local graph', async () => {
      const goal = makeGoalDetail({ group_id: group.id, title: 'Portfolio', artefact_count: 1 })
      const requests: string[] = []
      setup(goal)
      const goalNode = makeNode({ id: goal.id, label: 'Portfolio', group_id: group.id })
      const neighbour = makeNode({ id: 'apply', label: 'Apply to internships', group_id: career.id })
      const note = makeNode({ id: 'note', type: 'artefact', label: 'Brief', group_id: group.id, goal_id: goal.id, depth: 0, kind: null, status: null, progress: null })
      server.use(
        http.get(api('/graph'), ({ request }) => {
          const search = new URL(request.url).search
          requests.push(search)
          const withArtefacts = search.includes('include_artefacts=true')
          return HttpResponse.json(
            makeGraph({
              nodes: [goalNode, neighbour, ...(withArtefacts ? [note] : [])],
              edges: [
                { id: 'l1', source: goal.id, target: 'apply', type: 'supports', directed: true, via: null },
                ...(withArtefacts ? [{ id: 'a1', source: goal.id, target: 'note', type: 'attached' as const, directed: false, via: null }] : []),
              ],
            }),
          )
        }),
      )
      const card = (await screen.findByRole('heading', { name: 'Local graph' })).closest('section') as HTMLElement
      await within(card).findByRole('link', { name: /^Goal: Apply to internships/ })
      await userEvent.click(within(card).getByRole('checkbox', { name: 'Show artefacts' }))
      expect(await within(card).findByRole('link', { name: /^Artefact: Brief/ })).toBeInTheDocument()
      expect(requests).toContain('?include_closed=true&include_artefacts=true')
    })

    it('stays out of the way for an unconnected goal', async () => {
      setup(makeGoalDetail({ group_id: group.id, title: 'Alone' }))
      await screen.findByRole('heading', { name: 'Alone' })
      await screen.findByRole('heading', { name: /Connections/ })
      expect(screen.queryByRole('heading', { name: 'Local graph' })).not.toBeInTheDocument()
    })
  })

  describe('artefacts', () => {
    it('lists the artefacts kept on this goal', async () => {
      const goal = makeGoalDetail({ group_id: group.id, artefact_count: 1 })
      setup(goal, [goal], [makeArtefactSummary({ id: 'a1', title: 'Interview notes', file_count: 1 })])
      const card = await screen.findByRole('region', { name: /Artefacts/ })
      expect(await within(card).findByRole('link', { name: 'Interview notes' })).toHaveAttribute('href', '/artefacts/a1')
    })

    it('invites a first artefact', async () => {
      setup(makeGoalDetail({ group_id: group.id }))
      expect(await screen.findByText('Keep notes, plans and files for this goal.')).toBeInTheDocument()
    })

    it('creates an artefact named after the goal and opens it', async () => {
      const goal = makeGoalDetail({ group_id: group.id, title: 'ML course' })
      const posts: unknown[] = []
      server.use(
        http.post(api('/artefacts'), async ({ request }) => {
          posts.push(await request.json())
          return HttpResponse.json(makeArtefact({ id: 'new' }), { status: 201 })
        }),
      )
      const { user } = setup(goal)
      await user.click(await screen.findByRole('button', { name: 'New artefact' }))
      const dialog = screen.getByRole('dialog', { name: 'New artefact' })
      expect(within(dialog).getByRole('textbox', { name: 'Title' })).toHaveValue('ML course notes')
      await user.click(within(dialog).getByRole('button', { name: 'Create' }))
      expect(await screen.findByText('landed on artefact')).toBeInTheDocument()
      expect(posts).toEqual([{ goal_id: goal.id, title: 'ML course notes', body: '' }])
    })

    it('shows why an artefact could not be created', async () => {
      server.use(http.post(api('/artefacts'), () => apiError(409, 'conflict', 'You already have an artefact called ML course notes')))
      const { user } = setup(makeGoalDetail({ group_id: group.id, title: 'ML course' }))
      await user.click(await screen.findByRole('button', { name: 'New artefact' }))
      await user.click(within(screen.getByRole('dialog', { name: 'New artefact' })).getByRole('button', { name: 'Create' }))
      expect(await screen.findByText('You already have an artefact called ML course notes')).toBeInTheDocument()
    })

    it('says artefacts are kept when the goal is deleted', async () => {
      const goal = makeGoalDetail({ group_id: group.id, title: 'Apply', artefact_count: 2 })
      const { user } = setup(goal)
      await user.click(await screen.findByRole('button', { name: 'Delete goal' }))
      const dialog = screen.getByRole('dialog', { name: 'Delete Apply?' })
      expect(within(dialog).getByText(/Its 2 artefacts will be kept, unattached\./)).toBeInTheDocument()
    })
  })
})

describe('GoalDetailPage statuses', () => {
  function capturePatch(goal: GoalDetail, reply: (body: Record<string, unknown>) => Response | Promise<Response>) {
    const bodies: Record<string, unknown>[] = []
    server.use(
      http.patch(api(`/goals/${goal.id}`), async ({ request }) => {
        const body = (await request.json()) as Record<string, unknown>
        bodies.push(body)
        return reply(body)
      }),
    )
    return bodies
  }

  it('pauses a goal straight from the status menu', async () => {
    const goal = makeGoalDetail({ group_id: group.id })
    const bodies = capturePatch(goal, (b) => HttpResponse.json({ ...goal, ...b }))
    const { user } = setup(goal)
    await user.click(await screen.findByRole('button', { name: 'Status' }))
    await user.click(screen.getByRole('menuitem', { name: 'Paused' }))
    await waitFor(() => expect(bodies).toEqual([{ status: 'paused' }]))
  })

  it('asks why before failing a goal and sends the reason', async () => {
    const goal = makeGoalDetail({ group_id: group.id })
    const bodies = capturePatch(goal, (b) => HttpResponse.json({ ...goal, status: b.status, status_note: b.status_comment }))
    const { user } = setup(goal)
    await user.click(await screen.findByRole('button', { name: 'Status' }))
    await user.click(screen.getByRole('menuitem', { name: 'Failed…' }))
    const dialog = await screen.findByRole('dialog', { name: 'Mark as failed' })
    const submit = within(dialog).getByRole('button', { name: 'Set Failed' })
    expect(submit).toBeDisabled()
    await user.type(within(dialog).getByLabelText('Why?'), 'Vendor dropped')
    await user.click(submit)
    await waitFor(() => expect(bodies).toEqual([{ status: 'failed', status_comment: 'Vendor dropped' }]))
    await waitFor(() => expect(screen.queryByRole('dialog', { name: 'Mark as failed' })).not.toBeInTheDocument())
  })

  it("shows the server's reason when a status can't be set", async () => {
    const goal = makeGoalDetail({ group_id: group.id, status: 'blocked', blocked_by_links: true, status_note: 'Blocked by Get visa' })
    capturePatch(goal, () => apiError(422, 'validation_error', 'Invalid goal', [{ loc: ['body', 'status'], msg: 'Still blocked by Get visa', type: 'value_error' }]))
    const { user } = setup(goal)
    await user.click(await screen.findByRole('button', { name: 'Status' }))
    await user.click(screen.getByRole('menuitem', { name: 'Active' }))
    expect(await screen.findByText('Still blocked by Get visa')).toBeInTheDocument()
  })

  it('shows the status, its reason and the history', async () => {
    const goal = makeGoalDetail({
      group_id: group.id,
      status: 'blocked',
      status_note: 'Blocked by Get visa',
      blocked_by_links: true,
      status_history: [
        { id: 'h2', from_status: 'active', to_status: 'blocked', comment: 'Blocked by Get visa', automatic: true, created_at: '2026-12-20T10:00:00Z' },
        { id: 'h1', from_status: 'paused', to_status: 'active', comment: null, automatic: false, created_at: '2026-12-19T10:00:00Z' },
      ],
    })
    setup(goal)
    expect(await screen.findByText('Blocked', { selector: '[data-status]' })).toBeInTheDocument()
    const history = screen.getByRole('region', { name: 'Status history' })
    const rows = within(history).getAllByRole('listitem')
    expect(rows).toHaveLength(2)
    expect(rows[0]).toHaveTextContent('Active → Blocked')
    expect(rows[0]).toHaveTextContent('Blocked by Get visa')
    expect(rows[0]).toHaveTextContent('automatic')
    expect(rows[1]).toHaveTextContent('Paused → Active')
    expect(screen.getAllByText('Blocked by Get visa').length).toBeGreaterThanOrEqual(2)
  })

  it('hides the history when there is none', async () => {
    setup(makeGoalDetail({ group_id: group.id }))
    await screen.findByRole('button', { name: 'Status' })
    expect(screen.queryByRole('region', { name: 'Status history' })).not.toBeInTheDocument()
  })

  it("says a parent's progress comes from its subtasks", async () => {
    const goal = makeGoalDetail({
      group_id: group.id,
      kind: 'milestone',
      progress: 13 / 30,
      progress_label: 'From 3 subtasks',
      progress_source: 'subtasks',
      subtasks_counted: 3,
      own_progress: 0.9,
    })
    setup(goal)
    expect(await screen.findByText(/Your own steps don't count while subtasks do/)).toBeInTheDocument()
    expect(screen.getAllByText('From 3 subtasks').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText('43%').length).toBeGreaterThanOrEqual(1)
  })

  it('warns that cancelling also cancels the open subtasks', async () => {
    const goal = makeGoalDetail({
      group_id: group.id,
      children: [makeGoal({ title: 'A1' }), makeGoal({ title: 'A2', status: 'completed' })],
    })
    const { user } = setup(goal)
    await user.click(await screen.findByRole('button', { name: 'Status' }))
    await user.click(screen.getByRole('menuitem', { name: 'Cancelled…' }))
    const dialog = await screen.findByRole('dialog', { name: 'Mark as cancelled' })
    expect(dialog).toHaveTextContent("Its open subtasks are cancelled too, and come back when it's active again.")
  })

  it('warns that blocking also blocks the open subtasks', async () => {
    const goal = makeGoalDetail({ group_id: group.id, children: [makeGoal({ title: 'A1', status: 'paused' })] })
    const { user } = setup(goal)
    await user.click(await screen.findByRole('button', { name: 'Status' }))
    await user.click(screen.getByRole('menuitem', { name: 'Blocked…' }))
    const dialog = await screen.findByRole('dialog', { name: 'Mark as blocked' })
    expect(dialog).toHaveTextContent("Its open subtasks are blocked too, and come back when it's active again.")
  })

  it('gives no subtask warning without open subtasks', async () => {
    const goal = makeGoalDetail({ group_id: group.id, children: [makeGoal({ title: 'A2', status: 'completed' })] })
    const { user } = setup(goal)
    await user.click(await screen.findByRole('button', { name: 'Status' }))
    await user.click(screen.getByRole('menuitem', { name: 'Cancelled…' }))
    const dialog = await screen.findByRole('dialog', { name: 'Mark as cancelled' })
    expect(dialog).not.toHaveTextContent('subtasks')
  })
})
