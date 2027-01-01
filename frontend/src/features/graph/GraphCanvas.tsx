import { drag } from 'd3-drag'
import { select } from 'd3-selection'
import { zoom, zoomIdentity, type D3ZoomEvent, type ZoomTransform } from 'd3-zoom'
import { useEffect, useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent, type RefObject } from 'react'

import { COLORS } from '@/components/charts/chartTheme'
import { DataTable } from '@/components/charts/DataTable'
import { LINK_KINDS, HIERARCHY_EDGE_COLOR, isLinkKind, linkMeta, WIKILINK_EDGE_COLOR } from '@/features/goals/linkMeta'
import { groupFill } from '@/features/groups/groupColors'
import { formatPercent } from '@/lib/format'

import type { Graph, GraphEdge, GraphNode } from './api'
import { adjacency, goalTitlesOf, groupNamesOf, nodeRadius } from './graphModel'
import { computeLayout, endOf, type SimNode } from './layout'

const FALLBACK_SIZE = { width: 800, height: 480 } // jsdom has no layout
const LABEL_MIN_SCALE = 0.8

type Props = {
  graph: Graph
  /** Id of the heading that names the graph. */
  labelledBy: string
  onOpen: (node: GraphNode) => void
  /** Centred, ringed and marked as the current node. */
  focusId?: string
  /** Search matches: ringed and labelled. */
  highlight?: Set<string>
  /** Small embeds: frame every node and label each one briefly. */
  compact?: boolean
  /** Group names by id, for graphs that leave the group nodes out. */
  groupNames?: Map<string, string>
  /** Goal titles by id, to name an artefact's goal; defaults to the goals in `graph`. */
  goalTitles?: Map<string, string>
}

/**
 * A force-directed graph drawn as SVG (Obsidian-style): pan and zoom the canvas, drag nodes,
 * hover or focus a node to dim everything it isn't connected to. Every node is a keyboard link.
 */
export function GraphCanvas({ graph, labelledBy, onOpen, focusId, highlight, compact = false, groupNames: names, goalTitles: titles }: Props) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const { width, height } = useElementSize(wrapRef)
  // Each new layout starts from where the last one left the nodes (including dragged ones).
  // Kept in state and recomputed during render when its inputs change (React's pattern for
  // adjusting state to new props), so the previous layout is at hand without reading a ref.
  const [layout, setLayout] = useState(() => computeLayout(graph, { width, height }))
  const [inputs, setInputs] = useState({ graph, width, height })
  if (inputs.graph !== graph || inputs.width !== width || inputs.height !== height) {
    setInputs({ graph, width, height })
    setLayout(computeLayout(graph, { width, height }, positionsOf(layout.nodes)))
  }
  // The view is framed once per focus; refreshes and resizes keep the user's pan and zoom.
  const framedFor = useRef<string | null>(null)
  const neighbours = useMemo(() => adjacency(graph), [graph])
  const groupNames = useMemo(() => names ?? groupNamesOf(graph), [graph, names])
  const goalTitles = useMemo(() => titles ?? goalTitlesOf(graph), [graph, titles])
  const [transform, setTransform] = useState<ZoomTransform>(zoomIdentity)
  const [active, setActive] = useState<string | null>(null)
  const [, setFrame] = useState(0)
  const dragDistance = useRef(0)
  const markerId = `arrow-${useId().replace(/[^a-zA-Z0-9-]/g, '')}`

  // Pan and zoom. The explicit extent matters: d3's default reads svg.viewBox, which jsdom lacks.
  useEffect(() => {
    const svg = svgRef.current
    if (!svg) return
    const behavior = zoom<SVGSVGElement, unknown>()
      .scaleExtent([0.2, 4])
      .extent([
        [0, 0],
        [width, height],
      ])
      .on('zoom', (event: D3ZoomEvent<SVGSVGElement, unknown>) => setTransform(event.transform))
    const canvas = select(svg).call(behavior)
    const frameKey = `${compact ? 'fit' : 'focus'}:${focusId ?? ''}`
    if (framedFor.current === frameKey) {
      return () => {
        canvas.on('.zoom', null)
      }
    }
    framedFor.current = frameKey
    const focus = compact ? undefined : layout.nodes.find((n) => n.id === focusId)
    if (focus) {
      const scale = 1.2
      canvas.call(
        behavior.transform,
        zoomIdentity.translate(width / 2 - (focus.x ?? 0) * scale, height / 2 - (focus.y ?? 0) * scale).scale(scale),
      )
    } else {
      canvas.call(behavior.transform, fitTransform(layout.nodes, width, height))
    }
    return () => {
      canvas.on('.zoom', null)
    }
  }, [layout, focusId, width, height, compact])

  // Drag nodes; the simulation runs live only while dragging, then settles.
  useEffect(() => {
    const svg = svgRef.current
    if (!svg) return
    const { sim } = layout
    const byId = new Map(layout.nodes.map((n) => [n.id, n]))
    const nodeOf = (el: SVGGElement) => byId.get(el.dataset.id ?? '')
    sim.on('tick', () => setFrame((f) => f + 1))
    const behavior = drag<SVGGElement, unknown>()
      .on('start', function (event) {
        const node = nodeOf(this)
        if (!node) return
        dragDistance.current = 0
        if (!event.active) sim.alphaTarget(0.3).restart()
        node.fx = node.x
        node.fy = node.y
      })
      .on('drag', function (event) {
        const node = nodeOf(this)
        if (!node) return
        dragDistance.current += Math.abs(event.dx) + Math.abs(event.dy)
        node.fx = event.x
        node.fy = event.y
      })
      .on('end', function (event) {
        const node = nodeOf(this)
        if (!node) return
        if (!event.active) sim.alphaTarget(0)
        node.fx = null
        node.fy = null
      })
    const nodes = select(svg).selectAll<SVGGElement, unknown>('g[data-node]').call(behavior)
    return () => {
      nodes.on('.drag', null)
      sim.on('tick', null).stop()
    }
  }, [layout])

  const lit = active ? new Set([active, ...(neighbours.get(active) ?? [])]) : null
  const open = (node: GraphNode) => {
    if (dragDistance.current < 4) onOpen(node)
    dragDistance.current = 0
  }
  const onKey = (node: GraphNode) => (event: KeyboardEvent) => {
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault()
      onOpen(node)
    }
  }

  return (
    <div ref={wrapRef} className="relative h-full w-full">
      <svg
        ref={svgRef}
        aria-labelledby={labelledBy}
        width={width}
        height={height}
        className="block cursor-grab touch-none select-none active:cursor-grabbing"
      >
        <defs>
          {[
            ...LINK_KINDS.filter((k) => k.directed).map((k) => [k.value, k.color]),
            ['subtask', HIERARCHY_EDGE_COLOR],
            ['wikilink', WIKILINK_EDGE_COLOR],
            ...LINK_KINDS.filter((k) => k.directed).map((k) => [`derived-${k.value}`, k.color]),
            ['derived-subtask', HIERARCHY_EDGE_COLOR],
          ].map(
            ([kind, color]) => (
              <marker
                key={kind}
                id={`${markerId}-${kind}`}
                viewBox="0 0 10 10"
                refX="10"
                refY="5"
                markerWidth="7"
                markerHeight="7"
                orient="auto-start-reverse"
              >
                <path d="M0,0 L10,5 L0,10 z" fill={color} />
              </marker>
            ),
          )}
        </defs>
        <g transform={transform.toString()}>
          {layout.edges.map((edge) => {
            const source = endOf(edge.source)
            const target = endOf(edge.target)
            if (!source || !target) return null
            const [x2, y2] = edge.directed ? shorten(source, target, nodeRadius(target) + 2) : [target.x, target.y]
            const style = edgeStyle(edge)
            const dimmed = active !== null && source.id !== active && target.id !== active
            return (
              <line
                key={edge.id}
                x1={source.x}
                y1={source.y}
                x2={x2}
                y2={y2}
                stroke={style.color}
                strokeWidth={style.width}
                strokeDasharray={style.dash}
                strokeOpacity={dimmed ? 0.12 : style.opacity}
                markerEnd={edge.directed ? `url(#${markerId}-${style.marker})` : undefined}
              />
            )
          })}
          {layout.nodes.map((node) => {
            const r = nodeRadius(node)
            const highlighted = highlight?.has(node.id) ?? false
            const current = node.id === focusId
            const ringed = highlighted || current || active === node.id
            const closed = node.status === 'completed' || node.status === 'cancelled' || node.status === 'failed'
            const showLabel =
              compact ||
              node.type === 'group' ||
              ringed ||
              (lit?.has(node.id) ?? false) ||
              transform.k >= LABEL_MIN_SCALE
            return (
              <g
                key={node.id}
                data-node
                data-id={node.id}
                data-highlighted={highlighted ? 'true' : undefined}
                role="link"
                tabIndex={0}
                aria-label={nodeLabel(node, neighbours.get(node.id)?.size ?? 0, groupNames, goalTitles)}
                aria-current={current ? 'true' : undefined}
                transform={`translate(${node.x ?? 0},${node.y ?? 0})`}
                opacity={lit && !lit.has(node.id) ? 0.2 : 1}
                className="cursor-pointer outline-none"
                onClick={() => open(node)}
                onKeyDown={onKey(node)}
                onMouseEnter={() => setActive(node.id)}
                onMouseLeave={() => setActive(null)}
                onFocus={() => setActive(node.id)}
                onBlur={() => setActive(null)}
              >
                {node.type === 'artefact' ? (
                  // Square, half-filled: the layers differ by shape, not only colour.
                  <rect
                    x={-r}
                    y={-r}
                    width={2 * r}
                    height={2 * r}
                    rx={2}
                    fill={groupFill[node.color]}
                    fillOpacity={0.55}
                    stroke={ringed ? COLORS.ink : groupFill[node.color]}
                    strokeWidth={ringed ? 2.5 : 1.5}
                  />
                ) : (
                  <circle
                    r={r}
                    fill={groupFill[node.color]}
                    fillOpacity={closed ? 0.35 : 1}
                    stroke={ringed ? COLORS.ink : COLORS.surface}
                    strokeWidth={ringed ? 2.5 : 2}
                  />
                )}
                {showLabel && (
                  <text
                    y={r + 13}
                    textAnchor="middle"
                    fill={COLORS.ink}
                    fontSize={node.type === 'group' ? 12 : 11}
                    fontWeight={node.type === 'group' ? 600 : 400}
                    paintOrder="stroke"
                    stroke={COLORS.surface}
                    strokeWidth={3}
                    strokeLinejoin="round"
                    className="pointer-events-none"
                  >
                    {compact && !ringed ? truncate(node.label, 22) : node.label}
                  </text>
                )}
              </g>
            )
          })}
        </g>
      </svg>
      <DataTable
        caption="Connections in the graph"
        columns={['From', 'Relation', 'To']}
        rows={layout.edges.flatMap((edge) => {
          const source = endOf(edge.source)
          const target = endOf(edge.target)
          return source && target ? [[source.label, relationLabel(edge), target.label]] : []
        })}
      />
    </div>
  )
}

const truncate = (text: string, max: number) => (text.length > max ? `${text.slice(0, max - 1)}…` : text)

type EdgeStyle = { color: string; width: number; dash?: string; opacity: number; marker: string }

type EdgeKind = Pick<GraphEdge, 'type' | 'via' | 'directed'>

function edgeStyle(edge: EdgeKind): EdgeStyle {
  if (isLinkKind(edge.type)) {
    const meta = linkMeta(edge.type)
    return { color: meta.color, width: 1.5, dash: meta.dashed ? '4 4' : undefined, opacity: 0.85, marker: edge.type }
  }
  if (edge.type === 'attached') return { color: HIERARCHY_EDGE_COLOR, width: 1, dash: '2 3', opacity: 0.6, marker: 'attached' }
  if (edge.type === 'derived') {
    const via = edge.via ?? 'related'
    const color = via === 'subtask' ? HIERARCHY_EDGE_COLOR : linkMeta(via).color
    return { color, width: 1, dash: '1 3', opacity: 0.45, marker: `derived-${via}` }
  }
  if (edge.type === 'wikilink') return { color: WIKILINK_EDGE_COLOR, width: 1.25, opacity: 0.7, marker: 'wikilink' }
  return { color: HIERARCHY_EDGE_COLOR, width: 1.25, opacity: 0.85, marker: edge.type }
}

function relationLabel(edge: EdgeKind): string {
  const { type, via } = edge
  if (type === 'contains') return 'contains'
  if (type === 'subtask') return 'has subtask'
  if (type === 'attached') return 'has artefact'
  if (type === 'wikilink') return 'links to'
  if (type === 'derived') return `related via ${via === 'subtask' || !via ? 'subtask' : linkMeta(via).label.toLowerCase()}`
  return linkMeta(type).outgoing
}

function nodeLabel(
  node: GraphNode,
  degree: number,
  groupNames: Map<string, string>,
  goalTitles: Map<string, string>,
): string {
  const connections = `${degree} connection${degree === 1 ? '' : 's'}`
  if (node.type === 'group') return `Group: ${node.label}, ${connections}`
  if (node.type === 'artefact') {
    const goal = node.goal_id ? goalTitles.get(node.goal_id) : undefined
    return `Artefact: ${node.label}, on ${goal ?? 'no goal'}, ${connections}`
  }
  return [
    `Goal: ${node.label}`,
    node.group_id ? groupNames.get(node.group_id) : null,
    connections,
    node.progress != null ? `${formatPercent(node.progress)} done` : null,
    node.status && node.status !== 'active' ? node.status : null,
  ]
    .filter(Boolean)
    .join(', ')
}

/** Frame every node with some room for labels, without zooming in past 1.5×. */
function fitTransform(nodes: SimNode[], width: number, height: number): ZoomTransform {
  if (nodes.length === 0) return zoomIdentity
  const xs = nodes.map((n) => n.x ?? 0)
  const ys = nodes.map((n) => n.y ?? 0)
  const [minX, maxX, minY, maxY] = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)]
  const pad = 60 // room for labels below and beside the outermost nodes
  const scale = Math.min(1.5, width / (maxX - minX + 2 * pad), height / (maxY - minY + 2 * pad))
  return zoomIdentity
    .translate(width / 2 - ((minX + maxX) / 2) * scale, height / 2 - ((minY + maxY) / 2) * scale)
    .scale(scale)
}

const positionsOf = (nodes: SimNode[]) => new Map(nodes.map((n) => [n.id, { x: n.x ?? 0, y: n.y ?? 0 }]))

/** End a directed edge at the target's rim so its arrowhead stays visible. */
function shorten(source: SimNode, target: SimNode, by: number): [number, number] {
  const dx = (target.x ?? 0) - (source.x ?? 0)
  const dy = (target.y ?? 0) - (source.y ?? 0)
  const length = Math.hypot(dx, dy) || 1
  return [(target.x ?? 0) - (dx / length) * by, (target.y ?? 0) - (dy / length) * by]
}

/** The element's size, kept current; jsdom reports 0, so tests get a fixed fallback. */
function useElementSize(ref: RefObject<HTMLElement | null>) {
  const [size, setSize] = useState(FALLBACK_SIZE)
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    const update = (width: number, height: number) => {
      if (width > 0 && height > 0) setSize({ width: Math.round(width), height: Math.round(height) })
    }
    update(el.clientWidth, el.clientHeight)
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => update(entry.contentRect.width, entry.contentRect.height))
    observer.observe(el)
    return () => observer.disconnect()
  }, [ref])
  return size
}
