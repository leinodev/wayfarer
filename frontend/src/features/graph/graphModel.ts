/** Pure graph helpers: what to show, what is next to what, what matches a search. */
import type { Graph, GraphEdge, GraphNode } from './api'

export type GraphFilters = {
  /** Group → goal and parent → subtask edges. */
  hierarchy: boolean
  /** Links between goals. */
  links: boolean
  /** Groups to show; null shows all. */
  groups: Set<string> | null
  /** Goals, their artefacts (the shadow graph), or both. */
  layer: GraphLayer
}

export type GraphLayer = 'goals' | 'artefacts' | 'both'
export const GRAPH_LAYERS: GraphLayer[] = ['goals', 'artefacts', 'both']

/** Structure (group → goal, parent → subtask, goal → artefact), as opposed to links. */
export const isHierarchy = (edge: GraphEdge) =>
  edge.type === 'contains' || edge.type === 'subtask' || edge.type === 'attached'

function inLayer(node: GraphNode, layer: GraphLayer): boolean {
  if (layer === 'both') return true
  return layer === 'artefacts' ? node.type === 'artefact' : node.type !== 'artefact'
}

function induced(graph: Graph, keep: (node: GraphNode) => boolean, keepEdge: (edge: GraphEdge) => boolean): Graph {
  const nodes = graph.nodes.filter(keep)
  const ids = new Set(nodes.map((n) => n.id))
  return { nodes, edges: graph.edges.filter((e) => keepEdge(e) && ids.has(e.source) && ids.has(e.target)) }
}

export function filterGraph(graph: Graph, filters: GraphFilters): Graph {
  return induced(
    graph,
    (n) =>
      inLayer(n, filters.layer) &&
      // An unattached artefact belongs to no group, so any group filter hides it.
      (filters.groups === null || (n.group_id !== null && filters.groups.has(n.group_id))) &&
      // Without hierarchy edges a group node would float alone, so it goes too.
      (filters.hierarchy || n.type !== 'group'),
    (e) => (isHierarchy(e) ? filters.hierarchy : filters.links),
  )
}

/** Undirected neighbour sets. */
export function adjacency(graph: Graph): Map<string, Set<string>> {
  const out = new Map<string, Set<string>>(graph.nodes.map((n) => [n.id, new Set()]))
  for (const e of graph.edges) {
    out.get(e.source)?.add(e.target)
    out.get(e.target)?.add(e.source)
  }
  return out
}

/** The node and everything within `depth` hops of it, with the edges between them. */
export function neighbourhood(graph: Graph, focusId: string, depth = 1): Graph {
  const adj = adjacency(graph)
  if (!adj.has(focusId)) return { nodes: [], edges: [] }
  const seen = new Set([focusId])
  let frontier = [focusId]
  for (let hop = 0; hop < depth; hop++) {
    frontier = frontier.flatMap((id) => [...(adj.get(id) ?? [])].filter((n) => !seen.has(n)))
    for (const id of frontier) seen.add(id)
  }
  return induced(graph, (n) => seen.has(n.id), () => true)
}

/** Group names by group id, to name each goal's group. */
export const groupNamesOf = (graph: Graph) =>
  new Map(graph.nodes.filter((n) => n.type === 'group').map((n) => [n.id, n.label]))

export function matchNodes(graph: Graph, query: string): Set<string> {
  const q = query.trim().toLowerCase()
  if (!q) return new Set()
  return new Set(graph.nodes.filter((n) => n.label.toLowerCase().includes(q)).map((n) => n.id))
}

/** Goal ids to titles, to say which goal an artefact belongs to. Build it from the unfiltered graph. */
export const goalTitlesOf = (graph: Graph) =>
  new Map(graph.nodes.filter((n) => n.type === 'goal').map((n) => [n.id, n.label]))

/** Where opening a node goes. */
export function nodeHref(node: GraphNode): string {
  if (node.type === 'group') return `/goals?group=${node.id}`
  if (node.type === 'artefact') return `/artefacts/${node.id}`
  return `/goals/${node.id}`
}

/** Groups are the hubs; goals shrink a little with each level of nesting; artefacts are small squares. */
export function nodeRadius(node: GraphNode): number {
  if (node.type === 'group') return 14
  if (node.type === 'artefact') return 6
  return Math.max(5, 10 - 1.5 * (node.depth - 1))
}
