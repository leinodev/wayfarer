import { describe, expect, it } from 'vitest'

import { buildForest, descendantIds, flattenForest, type TreeNode } from './hierarchy'

type G = { id: string; parent_goal_id: string | null }
const g = (id: string, parent: string | null = null): G => ({ id, parent_goal_id: parent })

const shape = (forest: TreeNode<G>[]): unknown =>
  forest.map((n) => (n.children.length ? [n.goal.id, shape(n.children)] : n.goal.id))

describe('buildForest', () => {
  it('nests children under their parent and keeps the input order', () => {
    const goals = [g('1'), g('3'), g('A', '3'), g('B', '3'), g('X', 'B'), g('2')]
    expect(shape(buildForest(goals))).toEqual(['1', ['3', ['A', ['B', ['X']]]], '2'])
  })

  it('treats a goal whose parent is not in the list as a root', () => {
    expect(shape(buildForest([g('A', 'missing'), g('B', 'A')]))).toEqual([['A', ['B']]])
  })

  it('never loops on a cycle', () => {
    const forest = buildForest([g('A', 'B'), g('B', 'A'), g('C')])
    expect(forest.map((n) => n.goal.id)).toEqual(['C'])
  })
})

describe('flattenForest', () => {
  it('lists goals depth-first with their depth', () => {
    const flat = flattenForest(buildForest([g('1'), g('A', '1'), g('X', 'A'), g('2')]))
    expect(flat.map(({ goal, depth }) => `${goal.id}:${depth}`)).toEqual(['1:0', 'A:1', 'X:2', '2:0'])
  })
})

describe('descendantIds', () => {
  it('includes the goal itself and everything below it', () => {
    const goals = [g('1'), g('A', '1'), g('B', '1'), g('X', 'B'), g('2')]
    expect(descendantIds(goals, '1')).toEqual(new Set(['1', 'A', 'B', 'X']))
    expect(descendantIds(goals, 'X')).toEqual(new Set(['X']))
  })

  it('stops on a cycle', () => {
    expect(descendantIds([g('A', 'B'), g('B', 'A')], 'A')).toEqual(new Set(['A', 'B']))
  })
})
