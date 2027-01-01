import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { makeArtefact, makeArtefactFile, makeGoal, makeGraph, makeGroup, makeNode, makeRef, type Artefact, type Graph, type GraphNode } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { Landing, renderRoutes } from '@/test/utils'

import { ArtefactPage } from './ArtefactPage'

const group = makeGroup({ id: 'study', name: 'Study', color: 'violet' })
const course = makeRef({ id: 'course', title: 'ML course', group_id: 'study' })

const base = makeArtefact({
  id: 'a1',
  title: 'Week 4 retro',
  goal: course,
  body: '# What went well\n\nSee [[Course syllabus]].',
  refs: [{ title: 'Course syllabus', key: 'course syllabus', artefact: { id: 'syl', title: 'Course syllabus', goal_id: 'course' } }],
  files: [makeArtefactFile({ id: 'f1', filename: 'cv.pdf' })],
  backlinks: [{ id: 'b1', title: 'Study plan', goal_id: 'course' }],
  related: [
    {
      artefact: { id: 'r1', title: 'Portfolio brief', goal_id: 'portfolio' },
      goal: makeRef({ id: 'portfolio', title: 'Portfolio', group_id: 'study' }),
      via: 'supports',
      direction: 'outgoing',
    },
    {
      artefact: { id: 'r2', title: 'Reading list', goal_id: 'read' },
      goal: makeRef({ id: 'read', title: 'Read papers', group_id: 'study' }),
      via: 'subtask',
      direction: 'incoming',
    },
  ],
})

function setup(artefact: Artefact = base, graph: Graph = makeGraph()) {
  mockSignedIn()
  const patches: unknown[] = []
  server.use(
    http.get(api('/groups'), () => HttpResponse.json([group])),
    http.get(api('/goals'), () => HttpResponse.json([makeGoal({ id: 'course', title: 'ML course', group_id: 'study' })])),
    http.get(api('/graph'), () => HttpResponse.json(graph)),
    http.get(api('/artefacts/a1'), () => HttpResponse.json(artefact)),
    http.patch(api('/artefacts/a1'), async ({ request }) => {
      const body = (await request.json()) as Record<string, unknown>
      patches.push(body)
      if (body.title === 'Study plan') return apiError(409, 'conflict', 'You already have an artefact called Study plan')
      return HttpResponse.json({ ...artefact, ...body, goal: body.goal_id ? course : artefact.goal })
    }),
    http.delete(api('/artefacts/a1'), () => new HttpResponse(null, { status: 204 })),
  )
  const view = renderRoutes(
    [
      { path: '/artefacts/:artefactId', element: <ArtefactPage /> },
      { path: '/artefacts', element: <Landing name="artefacts" /> },
      { path: '/goals/:goalId', element: <Landing name="goal" /> },
    ],
    '/artefacts/a1',
  )
  return { ...view, patches }
}

describe('ArtefactPage', () => {
  it('shows the artefact, its files and how it connects', async () => {
    setup()
    expect(await screen.findByRole('heading', { name: 'Week 4 retro', level: 1 })).toBeInTheDocument()
    const crumbs = screen.getByRole('navigation', { name: 'Breadcrumb' })
    expect(within(crumbs).getByRole('link', { name: 'ML course' })).toHaveAttribute('href', '/goals/course')
    expect(screen.getByRole('listitem', { name: 'cv.pdf' })).toBeInTheDocument()
    const backlinks = screen.getByRole('region', { name: 'Linked from' })
    expect(within(backlinks).getByRole('link', { name: 'Study plan' })).toHaveAttribute('href', '/artefacts/b1')
    const related = screen.getByRole('region', { name: 'Related through goals' })
    expect(within(related).getByText('ML course supports Portfolio')).toBeInTheDocument()
    expect(within(related).getByText('ML course is a subtask of Read papers')).toBeInTheDocument()
  })

  it('explains a duplicate title', async () => {
    const { user, patches } = setup()
    await user.click(await screen.findByRole('button', { name: 'Edit title' }))
    const input = screen.getByRole('textbox', { name: 'Title' })
    await user.clear(input)
    await user.type(input, 'Study plan{Enter}')
    expect(await screen.findByText('You already have an artefact called Study plan')).toBeInTheDocument()
    expect(patches).toEqual([{ title: 'Study plan' }])
  })

  it('renames with Enter and cancels with Escape', async () => {
    const { user, patches } = setup()
    await user.click(await screen.findByRole('button', { name: 'Edit title' }))
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('textbox', { name: 'Title' })).not.toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Edit title' }))
    await user.type(screen.getByRole('textbox', { name: 'Title' }), ' notes{Enter}')
    expect(await screen.findByRole('heading', { name: 'Week 4 retro notes', level: 1 })).toBeInTheDocument()
    expect(patches).toEqual([{ title: 'Week 4 retro notes' }])
  })

  it('deletes and returns to its goal', async () => {
    const { user } = setup()
    await user.click(await screen.findByRole('button', { name: 'Delete artefact' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete this artefact?' })
    expect(dialog).toHaveTextContent('and its 1 file')
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))
    expect(await screen.findByText('landed on goal')).toBeInTheDocument()
  })

  it('attaches an unattached artefact to a goal', async () => {
    const { user, patches } = setup(makeArtefact({ id: 'a1', title: 'Loose note', goal: null }))
    const select = await screen.findByRole('combobox', { name: 'Attach to goal' })
    await within(select).findByRole('option', { name: 'ML course' })
    await user.selectOptions(select, 'course')
    await vi.waitFor(() => expect(patches).toEqual([{ goal_id: 'course' }]))
  })

  it('says when there are no connections yet', async () => {
    setup(makeArtefact({ id: 'a1', title: 'Alone', goal: course }))
    expect(await screen.findByText(/No connections yet/)).toBeInTheDocument()
  })

  it('shows its local graph: its goal and linked artefacts', async () => {
    const node = (over: Partial<GraphNode>) =>
      makeNode({ type: 'artefact', group_id: 'study', depth: 0, kind: null, status: null, progress: null, ...over })
    setup(base, makeGraph({
      nodes: [
        makeNode({ id: 'course', label: 'ML course', group_id: 'study' }),
        node({ id: 'a1', label: 'Week 4 retro', goal_id: 'course' }),
        node({ id: 'syl', label: 'Course syllabus', goal_id: 'course' }),
        node({ id: 'far', label: 'Far away', goal_id: null, group_id: null }),
      ],
      edges: [
        { id: 'attached:a1', source: 'course', target: 'a1', type: 'attached', directed: false, via: null },
        { id: 'attached:syl', source: 'course', target: 'syl', type: 'attached', directed: false, via: null },
        { id: 'wikilink:a1:syl', source: 'a1', target: 'syl', type: 'wikilink', directed: true, via: null },
        { id: 'wikilink:syl:far', source: 'syl', target: 'far', type: 'wikilink', directed: true, via: null },
      ],
    }))
    const card = (await screen.findByRole('heading', { name: 'Local graph' })).closest('section') as HTMLElement
    expect(await within(card).findByRole('link', { name: /^Goal: ML course/ })).toBeInTheDocument()
    expect(within(card).getByRole('link', { name: /^Artefact: Week 4 retro/ })).toHaveAttribute('aria-current', 'true')
    expect(within(card).getByRole('link', { name: /^Artefact: Course syllabus/ })).toBeInTheDocument()
    expect(within(card).queryByRole('link', { name: /^Artefact: Far away/ })).not.toBeInTheDocument()
    expect(within(card).getByRole('link', { name: 'Open in graph' })).toHaveAttribute('href', '/graph?layer=both&focus=a1')
  })

  it('handles a missing artefact', async () => {
    mockSignedIn()
    server.use(http.get(api('/artefacts/zzz'), () => apiError(404, 'not_found', 'Artefact not found')))
    renderRoutes([{ path: '/artefacts/:artefactId', element: <ArtefactPage /> }], '/artefacts/zzz')
    expect(await screen.findByText('Artefact not found')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Back to artefacts' })).toHaveAttribute('href', '/artefacts')
  })
})
