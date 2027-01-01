import {
  forceCollide,
  forceLink,
  forceManyBody,
  forceSimulation,
  forceX,
  forceY,
  type SimulationLinkDatum,
  type SimulationNodeDatum,
} from 'd3-force'

import type { Graph, GraphEdge, GraphNode } from './api'
import { nodeRadius } from './graphModel'

export type SimNode = GraphNode & SimulationNodeDatum
export type SimEdge = Omit<GraphEdge, 'source' | 'target'> & SimulationLinkDatum<SimNode>
export type Size = { width: number; height: number }
export type Positions = Map<string, { x: number; y: number }>

// Attached artefacts orbit their goal; derived edges barely pull, so the two layers don't collapse together.
const LINK_DISTANCE: Record<string, number> = { contains: 70, subtask: 50, attached: 36, derived: 150, wikilink: 110 }
const LINK_STRENGTH: Record<string, number> = { contains: 0.7, subtask: 0.7, attached: 0.8, derived: 0.04, wikilink: 0.2 }

/**
 * A stopped force simulation over copies of the graph (d3 mutates its nodes and resolves
 * edge ends to node objects, so query data must never go in directly).
 *
 * With `previous` positions (a refresh of the same graph) known nodes start where they were and
 * the simulation runs gently, so the picture settles instead of being redrawn from scratch.
 */
export function createSimulation(graph: Graph, size: Size, previous?: Positions) {
  const nodes: SimNode[] = graph.nodes.map((n) => ({ ...n, ...previous?.get(n.id) }))
  const edges: SimEdge[] = graph.edges.map((e) => ({ ...e }))
  if (previous && previous.size > 0) {
    // A new node starts beside a node it is connected to, or in the middle.
    const placed = new Map(nodes.filter((n) => n.x !== undefined).map((n) => [n.id, n]))
    for (const node of nodes) {
      if (node.x !== undefined) continue
      const edge = graph.edges.find((e) => (e.source === node.id && placed.has(e.target)) || (e.target === node.id && placed.has(e.source)))
      const anchor = edge ? placed.get(edge.source === node.id ? edge.target : edge.source) : undefined
      node.x = (anchor?.x ?? size.width / 2) + 12
      node.y = (anchor?.y ?? size.height / 2) + 12
    }
  }
  const sim = forceSimulation<SimNode, SimEdge>(nodes)
    .force(
      'link',
      forceLink<SimNode, SimEdge>(edges)
        .id((d) => d.id)
        // Structure keeps families tight; links between them are long and loose.
        .distance((e) => LINK_DISTANCE[e.type] ?? 120)
        .strength((e) => LINK_STRENGTH[e.type] ?? 0.15),
    )
    .force('charge', forceManyBody<SimNode>().strength(-260))
    .force('collide', forceCollide<SimNode>((d) => nodeRadius(d) + 14))
    .force('x', forceX<SimNode>(size.width / 2).strength(0.05))
    .force('y', forceY<SimNode>(size.height / 2).strength(0.05))
    .stop()
  if (previous && previous.size > 0) sim.alpha(0.1)
  return { sim, nodes, edges }
}

/** Run the simulation to rest synchronously: deterministic, and no animation frames needed. */
export function computeLayout(graph: Graph, size: Size, previous?: Positions, ticks = 300) {
  const layout = createSimulation(graph, size, previous)
  layout.sim.tick(ticks)
  return layout
}

/** An edge end after the simulation has resolved it to a node. */
export const endOf = (end: SimEdge['source']): SimNode | undefined => (typeof end === 'object' ? end : undefined)
