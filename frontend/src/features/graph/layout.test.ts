import { describe, expect, it } from 'vitest'

import { makeGraph, makeNode } from '@/test/fixtures'

import { computeLayout } from './layout'

const size = { width: 800, height: 500 }
const group = makeNode({ id: 'g', group_id: 'g', type: 'group', depth: 0 })
const nodes = [group, ...['a', 'b', 'c', 'd', 'e'].map((id) => makeNode({ id, group_id: 'g' }))]
const graph = makeGraph({
  nodes,
  edges: [
    { id: 'c:a', source: 'g', target: 'a', type: 'contains', directed: false, via: null },
    { id: 's:b', source: 'a', target: 'b', type: 'subtask', directed: true, via: null },
  ],
})
const distance = (p: { x?: number; y?: number }, q: { x?: number; y?: number }) =>
  Math.hypot((p.x ?? 0) - (q.x ?? 0), (p.y ?? 0) - (q.y ?? 0))

describe('computeLayout', () => {
  it('places every node at a finite position', () => {
    const { nodes: placed } = computeLayout(graph, size)
    expect(placed).toHaveLength(nodes.length)
    for (const n of placed) {
      expect(Number.isFinite(n.x)).toBe(true)
      expect(Number.isFinite(n.y)).toBe(true)
    }
  })

  it('is deterministic', () => {
    const first = computeLayout(graph, size).nodes.map((n) => [n.x, n.y])
    expect(computeLayout(graph, size).nodes.map((n) => [n.x, n.y])).toEqual(first)
  })

  it('pulls connected nodes closer than unconnected ones', () => {
    const byId = new Map(computeLayout(graph, size).nodes.map((n) => [n.id, n]))
    const at = (id: string) => byId.get(id) ?? {}
    const linked = distance(at('a'), at('b'))
    const unlinked = ['c', 'd', 'e'].map((id) => distance(at(id), at('b')))
    expect(linked).toBeLessThan(unlinked.reduce((sum, d) => sum + d, 0) / unlinked.length)
  })

  it('leaves the query data untouched', () => {
    const before = JSON.stringify(graph)
    computeLayout(graph, size)
    expect(JSON.stringify(graph)).toBe(before)
  })

  it('resolves edge ends to the placed nodes', () => {
    const { nodes: placed, edges } = computeLayout(graph, size)
    expect(edges[0].source).toBe(placed.find((n) => n.id === 'g'))
  })
})
