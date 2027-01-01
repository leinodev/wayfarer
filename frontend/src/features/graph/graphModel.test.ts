import { describe, expect, it } from 'vitest'

import { makeGraph, makeNode, type Graph } from '@/test/fixtures'

import { adjacency, filterGraph, goalTitlesOf, matchNodes, neighbourhood, nodeHref, nodeRadius, type GraphFilters } from './graphModel'

// Study ── Course ──▶ Portfolio ──supports──▶ Apply ── Career
//                                    Read ┄related┄ Apply
const study = makeNode({ id: 'study', group_id: 'study', type: 'group', label: 'Study', depth: 0, kind: null, status: null, progress: null })
const career = makeNode({ id: 'career', group_id: 'career', type: 'group', label: 'Career', depth: 0, kind: null, status: null, progress: null })
const course = makeNode({ id: 'course', label: 'Finish the ML course', group_id: 'study' })
const portfolio = makeNode({ id: 'portfolio', label: 'Portfolio', group_id: 'study', depth: 2 })
const read = makeNode({ id: 'read', label: 'Read 20 minutes', group_id: 'study' })
const apply = makeNode({ id: 'apply', label: 'Apply to internships', group_id: 'career' })
const edge = (id: string, source: string, target: string, type: Graph['edges'][number]['type'], directed = true) => ({
  id,
  source,
  target,
  type,
  directed,
  via: null,
})
const graph = makeGraph({
  nodes: [study, career, course, portfolio, read, apply],
  edges: [
    edge('c1', 'study', 'course', 'contains', false),
    edge('c2', 'study', 'read', 'contains', false),
    edge('c3', 'career', 'apply', 'contains', false),
    edge('s1', 'course', 'portfolio', 'subtask'),
    edge('l1', 'portfolio', 'apply', 'supports'),
    edge('l2', 'read', 'apply', 'related', false),
  ],
})
const all: GraphFilters = { hierarchy: true, links: true, groups: null, layer: 'both' }
const ids = (g: Graph) => g.nodes.map((n) => n.id).sort()
const edgeIds = (g: Graph) => g.edges.map((e) => e.id).sort()

describe('filterGraph', () => {
  it('keeps everything by default', () => {
    expect(filterGraph(graph, all)).toEqual(graph)
  })

  it('hides the hierarchy but keeps goals, dropping group nodes', () => {
    const g = filterGraph(graph, { ...all, hierarchy: false })
    expect(edgeIds(g)).toEqual(['l1', 'l2'])
    expect(ids(g)).toEqual(['apply', 'course', 'portfolio', 'read'])
  })

  it('hides links', () => {
    expect(edgeIds(filterGraph(graph, { ...all, links: false }))).toEqual(['c1', 'c2', 'c3', 's1'])
  })

  it('shows only the chosen groups, with no edges into hidden ones', () => {
    const g = filterGraph(graph, { ...all, groups: new Set(['study']) })
    expect(ids(g)).toEqual(['course', 'portfolio', 'read', 'study'])
    expect(edgeIds(g)).toEqual(['c1', 'c2', 's1'])
  })
})

describe('neighbourhood', () => {
  it('collects the nodes within the given number of hops, in both directions', () => {
    expect(ids(neighbourhood(graph, 'portfolio'))).toEqual(['apply', 'course', 'portfolio'])
    expect(ids(neighbourhood(graph, 'portfolio', 2))).toEqual(['apply', 'career', 'course', 'portfolio', 'read', 'study'])
    expect(edgeIds(neighbourhood(graph, 'portfolio'))).toEqual(['l1', 's1'])
  })

  it('is empty for an unknown node', () => {
    expect(neighbourhood(graph, 'nope').nodes).toEqual([])
  })
})

describe('adjacency', () => {
  it('ignores direction', () => {
    const adj = adjacency(graph)
    expect([...(adj.get('apply') ?? [])].sort()).toEqual(['career', 'portfolio', 'read'])
  })
})

describe('matchNodes', () => {
  it('matches labels case-insensitively and ignores a blank query', () => {
    expect([...matchNodes(graph, '  ml ')]).toEqual(['course'])
    expect(matchNodes(graph, '   ').size).toBe(0)
  })
})

describe('nodeRadius', () => {
  it('draws groups largest and deeper subtasks smaller', () => {
    expect(nodeRadius(study)).toBeGreaterThan(nodeRadius(course))
    expect(nodeRadius(course)).toBeGreaterThan(nodeRadius(portfolio))
    expect(nodeRadius(makeNode({ depth: 9 }))).toBeGreaterThanOrEqual(5)
  })
})

const note = makeNode({ id: 'note', type: 'artefact', label: 'Week 4 retro', group_id: 'study', goal_id: 'course', depth: 0, kind: null, status: null, progress: null })
const brief = makeNode({ id: 'brief', type: 'artefact', label: 'Brief', group_id: 'career', goal_id: 'apply', depth: 0, kind: null, status: null, progress: null })
const loose = makeNode({ id: 'loose', type: 'artefact', label: 'Loose', group_id: null, depth: 0, kind: null, status: null, progress: null })
const shadow = makeGraph({
  nodes: [...graph.nodes, note, brief, loose],
  edges: [
    ...graph.edges,
    edge('attached:note', 'course', 'note', 'attached', false),
    edge('attached:brief', 'apply', 'brief', 'attached', false),
    { ...edge('derived:l1:note:brief', 'note', 'brief', 'derived'), via: 'supports' as const },
    edge('wikilink:note:loose', 'note', 'loose', 'wikilink'),
  ],
})

describe('filterGraph layers', () => {
  it('shows only goals on the goals layer', () => {
    const g = filterGraph(shadow, { ...all, layer: 'goals' })
    expect(g.nodes.some((n) => n.type === 'artefact')).toBe(false)
    expect(edgeIds(g)).toEqual(edgeIds(graph))
  })

  it('shows only artefacts and their own edges on the artefacts layer', () => {
    const g = filterGraph(shadow, { ...all, layer: 'artefacts' })
    expect(ids(g)).toEqual(['brief', 'loose', 'note'])
    expect(edgeIds(g)).toEqual(['derived:l1:note:brief', 'wikilink:note:loose'])
  })

  it('shows both layers together', () => {
    expect(filterGraph(shadow, all)).toEqual(shadow)
  })

  it('hides unattached artefacts once a group filter is on', () => {
    const g = filterGraph(shadow, { ...all, groups: new Set(['study']) })
    expect(ids(g)).toContain('note')
    expect(ids(g)).not.toContain('loose')
    expect(ids(g)).not.toContain('brief')
  })

  it('treats derived and wikilink edges as links and attachments as hierarchy', () => {
    const noLinks = filterGraph(shadow, { ...all, links: false })
    expect(edgeIds(noLinks).filter((e) => /^(derived|wikilink)/.test(e))).toEqual([])
    expect(edgeIds(noLinks)).toContain('attached:note')
    const flat = filterGraph(shadow, { ...all, hierarchy: false })
    expect(edgeIds(flat).filter((e) => e.startsWith('attached'))).toEqual([])
    expect(ids(flat)).toContain('note')
  })
})

describe('nodeHref', () => {
  it('opens groups, goals and artefacts on their own pages', () => {
    expect(nodeHref(study)).toBe('/goals?group=study')
    expect(nodeHref(course)).toBe('/goals/course')
    expect(nodeHref(note)).toBe('/artefacts/note')
  })
})

describe('goalTitlesOf', () => {
  it('maps goal ids to titles', () => {
    expect(goalTitlesOf(shadow).get('course')).toBe('Finish the ML course')
    expect(goalTitlesOf(shadow).has('note')).toBe(false)
  })
})

describe('nodeRadius for artefacts', () => {
  it('draws artefacts small', () => {
    expect(nodeRadius(note)).toBe(6)
  })
})
