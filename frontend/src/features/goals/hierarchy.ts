/** Goals nest via `parent_goal_id` (subtasks). Pure helpers over flat goal lists. */

type Treeable = { id: string; parent_goal_id: string | null }

export type TreeNode<T extends Treeable> = { goal: T; children: TreeNode<T>[] }

/**
 * Roots are goals without a parent, or whose parent is not in the list (so a filtered list
 * never hides anything). Input order is kept at every level.
 */
export function buildForest<T extends Treeable>(goals: T[]): TreeNode<T>[] {
  const ids = new Set(goals.map((g) => g.id))
  const byParent = new Map<string, T[]>()
  for (const goal of goals) {
    if (goal.parent_goal_id && ids.has(goal.parent_goal_id)) {
      byParent.set(goal.parent_goal_id, [...(byParent.get(goal.parent_goal_id) ?? []), goal])
    }
  }
  const seen = new Set<string>()
  const grow = (goal: T): TreeNode<T> => {
    seen.add(goal.id)
    const children = (byParent.get(goal.id) ?? []).filter((c) => !seen.has(c.id)).map(grow)
    return { goal, children }
  }
  return goals.filter((g) => !g.parent_goal_id || !ids.has(g.parent_goal_id)).map(grow)
}

/** Depth-first, with depth (0 = directly in the group). */
export function flattenForest<T extends Treeable>(forest: TreeNode<T>[]): { goal: T; depth: number }[] {
  const out: { goal: T; depth: number }[] = []
  const walk = (nodes: TreeNode<T>[], depth: number) => {
    for (const node of nodes) {
      out.push({ goal: node.goal, depth })
      walk(node.children, depth + 1)
    }
  }
  walk(forest, 0)
  return out
}

/** The goal and every goal below it: none of these can become its parent. */
export function descendantIds(goals: Treeable[], id: string): Set<string> {
  const out = new Set([id])
  const queue = [id]
  while (queue.length > 0) {
    const current = queue.shift()
    for (const goal of goals) {
      if (goal.parent_goal_id === current && !out.has(goal.id)) {
        out.add(goal.id)
        queue.push(goal.id)
      }
    }
  }
  return out
}
