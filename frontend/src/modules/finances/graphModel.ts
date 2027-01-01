import type { FinGraph } from './api'

export type GraphNode = FinGraph['nodes'][number]
export type GraphEdge = FinGraph['edges'][number]

export const NODE_COLOR: Record<GraphNode['type'], string> = {
  income: '#4ade80',
  expense: '#f87171',
  category: '#a78bfa',
  goal: '#fbbf24',
  asset: '#38bdf8',
  liability: '#fb923c',
}

/** Where a node leads: items open in the Items tab, assets in theirs, goals in core. */
export function nodeHref(node: GraphNode): string {
  if (node.type === 'goal') return `/goals/${node.id.slice('goal:'.length)}`
  if (node.type === 'category') return '/finances?tab=categories'
  if (node.type === 'asset' || node.type === 'liability') return `/finances?tab=assets&asset=${node.id.slice('asset:'.length)}`
  return `/finances?tab=items&item=${node.id}`
}

export const isItem = (n: GraphNode) => n.type === 'income' || n.type === 'expense'

/** Sums of `funds` edges in and out of each item. */
export function fundedTotals(graph: FinGraph) {
  const into = new Map<string, number>()
  const out = new Map<string, number>()
  for (const e of graph.edges) {
    if (e.type !== 'funds' || !e.value) continue
    out.set(e.source, (out.get(e.source) ?? 0) + e.value)
    into.set(e.target, (into.get(e.target) ?? 0) + e.value)
  }
  return { into, out }
}

export type FlowNode = { id: string; label: string; kind: 'income' | 'expense' | 'unallocated' | 'unfunded' }
export type FlowLink = { source: string; target: string; value: number }

/**
 * Sankey input: incomes on the left, expenses on the right; what an income does not fund flows
 * into "Unallocated", and what no income covers comes from "Unfunded". Zero flows are dropped
 * (d3-sankey cannot lay them out).
 */
export function flowData(graph: FinGraph): { nodes: FlowNode[]; links: FlowLink[] } {
  const items = graph.nodes.filter(isItem)
  const { into, out } = fundedTotals(graph)
  const ids = new Set(items.map((n) => n.id))
  const links: FlowLink[] = graph.edges
    .filter((e) => e.type === 'funds' && (e.value ?? 0) > 0 && ids.has(e.source) && ids.has(e.target))
    .map((e) => ({ source: e.source, target: e.target, value: e.value ?? 0 }))
  for (const n of items) {
    const rest = Math.round((n.value - (n.type === 'income' ? out.get(n.id) ?? 0 : into.get(n.id) ?? 0)) * 100) / 100
    if (rest <= 0) continue
    if (n.type === 'income') links.push({ source: n.id, target: 'unallocated', value: rest })
    else links.push({ source: 'unfunded', target: n.id, value: rest })
  }
  const used = new Set(links.flatMap((l) => [l.source, l.target]))
  const nodes: FlowNode[] = [
    ...items.filter((n) => used.has(n.id)).map((n) => ({ id: n.id, label: n.label, kind: n.type as 'income' | 'expense' })),
    ...(used.has('unallocated') ? [{ id: 'unallocated', label: 'Unallocated', kind: 'unallocated' as const }] : []),
    ...(used.has('unfunded') ? [{ id: 'unfunded', label: 'Unfunded', kind: 'unfunded' as const }] : []),
  ]
  return { nodes, links }
}
