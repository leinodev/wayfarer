import { fireEvent, screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { makeGraph, makeNode, type Graph } from '@/test/fixtures'
import { api, mockSignedIn, server } from '@/test/server'
import { renderRoutes } from '@/test/utils'

import { GraphPage } from './GraphPage'

const group = (id: string, label: string) =>
  makeNode({ id, group_id: id, type: 'group', label, depth: 0, kind: null, status: null, progress: null })
const study = group('study', 'Study')
const career = group('career', 'Career')
const course = makeNode({ id: 'course', label: 'Finish the ML course', group_id: 'study' })
const portfolio = makeNode({ id: 'portfolio', label: 'Portfolio', group_id: 'study', depth: 2, progress: 0.4 })
const apply = makeNode({ id: 'apply', label: 'Apply to internships', group_id: 'career' })
const graph = makeGraph({
  nodes: [study, career, course, portfolio, apply],
  edges: [
    { id: 'c1', source: 'study', target: 'course', type: 'contains', directed: false, via: null },
    { id: 'c2', source: 'career', target: 'apply', type: 'contains', directed: false, via: null },
    { id: 's1', source: 'course', target: 'portfolio', type: 'subtask', directed: true, via: null },
    { id: 'l1', source: 'portfolio', target: 'apply', type: 'supports', directed: true, via: null },
  ],
})

function setup(data: Graph = graph, path = '/graph') {
  mockSignedIn()
  const requests: string[] = []
  server.use(
    http.get(api('/graph'), ({ request }) => {
      requests.push(new URL(request.url).search)
      return HttpResponse.json(data)
    }),
  )
  const view = renderRoutes(
    [
      { path: '/graph', element: <GraphPage /> },
      { path: '/goals/:goalId', element: <p>goal page</p> },
      { path: '/goals', element: <p>goals page</p> },
    ],
    path,
  )
  return { ...view, requests }
}

const relations = () =>
  within(screen.getByRole('table', { name: 'Connections in the graph' }))
    .getAllByRole('row')
    .slice(1)
    .map((row) => row.textContent)

describe('GraphPage', () => {
  it('draws every group and goal as a focusable node', async () => {
    setup()
    expect(await screen.findByRole('link', { name: 'Group: Study, 1 connection' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Goal: Portfolio, Study, 2 connections, 40% done' })).toHaveAttribute(
      'tabindex',
      '0',
    )
    expect(relations()).toEqual([
      'StudycontainsFinish the ML course',
      'CareercontainsApply to internships',
      'Finish the ML coursehas subtaskPortfolio',
      'PortfoliosupportsApply to internships',
    ])
  })

  it('opens a goal from the keyboard', async () => {
    const { user } = setup()
    const node = await screen.findByRole('link', { name: /^Goal: Portfolio/ })
    node.focus()
    await user.keyboard('{Enter}')
    expect(await screen.findByText('goal page')).toBeInTheDocument()
  })

  it('opens a group on the goals page', async () => {
    const { user, router } = setup()
    const node = await screen.findByRole('link', { name: /^Group: Career/ })
    node.focus()
    await user.keyboard('{Enter}')
    expect(await screen.findByText('goals page')).toBeInTheDocument()
    expect(router.state.location.search).toBe('?group=career')
  })

  it('highlights search matches', async () => {
    const { user } = setup()
    await screen.findByRole('link', { name: /^Goal: Portfolio/ })
    await user.type(screen.getByRole('searchbox', { name: 'Search goals' }), 'port')
    expect(screen.getByRole('link', { name: /^Goal: Portfolio/ })).toHaveAttribute('data-highlighted', 'true')
    expect(screen.getByRole('link', { name: /^Goal: Apply/ })).not.toHaveAttribute('data-highlighted')
  })

  it('hides links or the hierarchy on request', async () => {
    const { user } = setup()
    await screen.findByRole('link', { name: /^Goal: Portfolio/ })
    await user.click(screen.getByRole('checkbox', { name: 'Links' }))
    expect(relations()).not.toContain('PortfoliosupportsApply to internships')
    await user.click(screen.getByRole('checkbox', { name: 'Links' }))
    await user.click(screen.getByRole('checkbox', { name: 'Hierarchy' }))
    expect(relations()).toEqual(['PortfoliosupportsApply to internships'])
    expect(screen.queryByRole('link', { name: /^Group:/ })).not.toBeInTheDocument()
  })

  it('filters by group', async () => {
    const { user } = setup()
    await screen.findByRole('link', { name: /^Goal: Portfolio/ })
    await user.click(screen.getByRole('button', { name: 'Career' }))
    expect(screen.getByRole('button', { name: 'Career' })).toHaveAttribute('aria-pressed', 'false')
    expect(screen.queryByRole('link', { name: /^Goal: Apply/ })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^Goal: Portfolio/ })).toBeInTheDocument()
  })

  it('asks for completed goals only when shown', async () => {
    const { user, requests } = setup()
    await screen.findByRole('link', { name: /^Goal: Portfolio/ })
    await user.click(screen.getByRole('checkbox', { name: 'Show completed' }))
    await screen.findByRole('link', { name: /^Goal: Portfolio/ })
    expect(requests).toEqual(['', '?include_closed=true'])
  })

  it('marks the focused goal from the URL', async () => {
    setup(graph, '/graph?focus=portfolio')
    expect(await screen.findByRole('link', { name: /^Goal: Portfolio/ })).toHaveAttribute('aria-current', 'true')
  })

  it('points a new user at the goals page', async () => {
    setup(makeGraph())
    expect(await screen.findByText('Nothing to connect yet')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to goals' })).toHaveAttribute('href', '/goals')
  })

  describe('artefact layer', () => {
    const note = makeNode({ id: 'note', type: 'artefact', label: 'Week 4 retro', group_id: 'study', goal_id: 'course', depth: 0, kind: null, status: null, progress: null })
    const shadow = makeGraph({
      nodes: [...graph.nodes, note],
      edges: [...graph.edges, { id: 'attached:note', source: 'course', target: 'note', type: 'attached', directed: false, via: null }],
    })

    function setupLayers(path = '/graph') {
      mockSignedIn()
      const requests: string[] = []
      server.use(
        http.get(api('/graph'), ({ request }) => {
          const search = new URL(request.url).search
          requests.push(search)
          return HttpResponse.json(search.includes('include_artefacts=true') ? shadow : graph)
        }),
      )
      const view = renderRoutes(
        [
          { path: '/graph', element: <GraphPage /> },
          { path: '/artefacts/:id', element: <p>artefact page</p> },
        ],
        path,
      )
      return { ...view, requests }
    }

    it('shows goals only, with the plain request, by default', async () => {
      const { requests } = setupLayers()
      await screen.findByRole('link', { name: /^Goal: Finish the ML course/ })
      expect(screen.getByRole('radio', { name: 'Goals' })).toBeChecked()
      expect(requests).toEqual([''])
      expect(screen.queryByRole('link', { name: /^Artefact:/ })).not.toBeInTheDocument()
    })

    it('adds artefacts on the Both layer and opens one', async () => {
      const { user, requests, router } = setupLayers()
      await screen.findByRole('link', { name: /^Goal: Finish the ML course/ })
      await user.click(screen.getByRole('radio', { name: 'Both' }))
      const artefact = await screen.findByRole('link', { name: 'Artefact: Week 4 retro, on Finish the ML course, 1 connection' })
      expect(requests).toContain('?include_artefacts=true')
      expect(router.state.location.search).toBe('?layer=both')
      expect(within(screen.getByRole('list', { name: 'Legend' })).getByText('Artefact')).toBeInTheDocument()
      expect(screen.getByRole('searchbox', { name: 'Search goals and artefacts' })).toBeInTheDocument()
      fireEvent.click(artefact)
      expect(await screen.findByText('artefact page')).toBeInTheDocument()
    })

    it('hides goals on the Artefacts layer but still names their goal', async () => {
      setupLayers('/graph?layer=artefacts')
      expect(await screen.findByRole('link', { name: /^Artefact: Week 4 retro, on Finish the ML course/ })).toBeInTheDocument()
      expect(screen.queryByRole('link', { name: /^Goal:/ })).not.toBeInTheDocument()
    })

    it('focuses an artefact from the URL and ignores an unknown layer', async () => {
      setupLayers('/graph?layer=both&focus=note')
      expect(await screen.findByRole('link', { name: /^Artefact: Week 4 retro/ })).toHaveAttribute('aria-current', 'true')
    })

    it('falls back to goals for an unknown layer', async () => {
      const { requests } = setupLayers('/graph?layer=nope')
      await screen.findByRole('link', { name: /^Goal: Finish the ML course/ })
      expect(screen.getByRole('radio', { name: 'Goals' })).toBeChecked()
      expect(requests).toEqual([''])
    })
  })
})

