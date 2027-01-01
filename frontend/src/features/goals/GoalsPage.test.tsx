import { screen, within } from '@testing-library/react'
import { addDays } from 'date-fns'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { parseISODate, todayIn, toISODate } from '@/lib/dates'
import { makeGoal, makeGroup, type Goal, type Group } from '@/test/fixtures'
import { api, mockSignedIn, server, testUser } from '@/test/server'
import { renderPage } from '@/test/utils'

import { GoalsPage } from './GoalsPage'

function mockData(groups: Group[], goals: Goal[]) {
  server.use(
    http.get(api('/groups'), () => HttpResponse.json(groups)),
    http.get(api('/goals'), ({ request }) => {
      const groupId = new URL(request.url).searchParams.get('group_id')
      return HttpResponse.json(goals.filter((g) => !groupId || g.group_id === groupId))
    }),
  )
}

function setup() {
  mockSignedIn()
  return renderPage(<GoalsPage />, '/goals', [{ path: '/goals/:goalId', element: <p>detail</p> }])
}

describe('GoalsPage', () => {
  it('guides a new user to create their first group', async () => {
    const groups: Group[] = []
    let created: unknown
    server.use(
      http.get(api('/groups'), () => HttpResponse.json(groups)),
      http.get(api('/goals'), () => HttpResponse.json([])),
      http.post(api('/groups'), async ({ request }) => {
        created = await request.json()
        const group = makeGroup({ name: 'Internship' })
        groups.push(group)
        return HttpResponse.json(group, { status: 201 })
      }),
    )
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: 'Create a group' }))
    const dialog = screen.getByRole('dialog', { name: 'New group' })
    expect(within(dialog).getByLabelText('Name')).toHaveFocus()
    await user.type(within(dialog).getByLabelText('Name'), 'Internship')
    await user.click(within(dialog).getByRole('radio', { name: 'sky' }))
    await user.click(within(dialog).getByRole('button', { name: 'Create group' }))
    expect(created).toEqual({ name: 'Internship', description: null, color: 'sky' })
    expect(await screen.findByRole('button', { name: /Internship/ })).toBeInTheDocument()
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })

  it('shows the goals of the selected group', async () => {
    const internship = makeGroup({ name: 'Internship', goal_count: 1, avg_progress: 0.4 })
    const health = makeGroup({ name: 'Health', goal_count: 1 })
    const deadline = toISODate(addDays(parseISODate(todayIn(testUser.timezone)), 3))
    mockData(
      [internship, health],
      [
        makeGoal({
          group_id: internship.id,
          title: 'Apply to internships',
          progress: 0.4,
          progress_label: '12 / 30 applications',
          priority: 2,
          deadline,
        }),
        makeGoal({ group_id: health.id, title: 'Workout', kind: 'habit' }),
      ],
    )
    const { user } = setup()
    const card = await screen.findByRole('link', { name: /Apply to internships/ })
    expect(screen.getByRole('button', { name: 'Internship, 1 goal, 40% average progress' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Health, 1 goal' })).toBeInTheDocument()
    expect(card).toHaveAccessibleName(
      'Apply to internships, High priority, 12 / 30 applications, Due in 3 days',
    )
    expect(card).toHaveTextContent('12 / 30 applications')
    expect(card).toHaveTextContent('Due in 3 days')
    expect(card).toHaveTextContent('High')
    expect(screen.queryByText('Workout')).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: /Health/ }))
    expect(await screen.findByRole('link', { name: /Workout/ })).toBeInTheDocument()
    expect(screen.queryByText('Apply to internships')).not.toBeInTheDocument()
  })

  it('shows subtasks nested under their parent, collapsibly', async () => {
    const study = makeGroup({ name: 'Study', goal_count: 3 })
    const course = makeGoal({ group_id: study.id, title: 'Finish the ML course' })
    const portfolio = makeGoal({ group_id: study.id, title: 'Portfolio', parent_goal_id: course.id })
    const deploy = makeGoal({ group_id: study.id, title: 'Deploy', parent_goal_id: portfolio.id })
    const reading = makeGoal({ group_id: study.id, title: 'Read 20 minutes' })
    mockData([study], [course, portfolio, deploy, reading])
    const { user } = setup()

    const courseLink = await screen.findByRole('link', { name: /^Finish the ML course/ })
    const courseItem = courseLink.closest('li') as HTMLElement
    expect(within(courseItem).getByRole('link', { name: /^Portfolio/ })).toBeInTheDocument()
    expect(within(courseItem).getByRole('link', { name: /^Deploy/ })).toBeInTheDocument()
    const readingItem = screen.getByRole('link', { name: /^Read 20 minutes/ }).closest('li') as HTMLElement
    expect(within(readingItem).queryByRole('link', { name: /^Portfolio/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Collapse Read 20 minutes' })).not.toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: 'Collapse Finish the ML course' }))
    expect(screen.queryByRole('link', { name: /^Portfolio/ })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^Finish the ML course.*1 subtask/ })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Expand Finish the ML course' }))
    expect(screen.getByRole('link', { name: /^Portfolio/ })).toBeInTheDocument()
  })

  it('creates a goal in the selected group', async () => {
    const internship = makeGroup({ name: 'Internship' })
    mockData([internship], [])
    let body: Record<string, unknown> | undefined
    server.use(
      http.post(api('/goals'), async ({ request }) => {
        body = (await request.json()) as Record<string, unknown>
        return HttpResponse.json(makeGoal({ group_id: internship.id }), { status: 201 })
      }),
    )
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: 'New goal' }))
    const dialog = screen.getByRole('dialog', { name: 'New goal' })
    await user.type(within(dialog).getByLabelText('Title'), 'Apply to internships')
    await user.type(within(dialog).getByLabelText('Target amount'), '30')
    await user.click(within(dialog).getByRole('button', { name: 'Create goal' }))
    await screen.findByText('detail')
    expect(body).toMatchObject({ group_id: internship.id, title: 'Apply to internships' })
  })

  it('deletes a group after confirmation', async () => {
    const internship = makeGroup({ name: 'Internship' })
    mockData([internship], [])
    let deleted = false
    server.use(
      http.delete(api(`/groups/${internship.id}`), () => {
        deleted = true
        return new HttpResponse(null, { status: 204 })
      }),
    )
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: 'Delete group' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete Internship?' })
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))
    await screen.findByRole('button', { name: 'Create a group' }).catch(() => null)
    expect(deleted).toBe(true)
  })

  it('closes dialogs with Escape', async () => {
    mockData([makeGroup()], [])
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: 'New goal' }))
    expect(screen.getByRole('dialog')).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
  })
})
