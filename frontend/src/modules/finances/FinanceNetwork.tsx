import { forceCollide, forceLink, forceManyBody, forceSimulation, forceX, forceY, type SimulationNodeDatum } from 'd3-force'
import { select } from 'd3-selection'
import { zoom, zoomIdentity, type D3ZoomEvent, type ZoomTransform } from 'd3-zoom'
import { useEffect, useLayoutEffect, useMemo, useRef, useState, type RefObject } from 'react'
import { useHref, useNavigate } from 'react-router'

import { groupFill, type GroupColor } from '@/features/groups/groupColors'

import type { FinGraph } from './api'
import { NODE_COLOR, nodeHref, type GraphNode } from './graphModel'
import { formatMoney } from './money'

const FALLBACK_SIZE = { width: 800, height: 420 } // jsdom has no layout
const WARN = '#fbbf24'

type SimNode = GraphNode & SimulationNodeDatum & { r: number }
type Area = { id: string; label: string; color: string; members: SimNode[]; x: number; y: number; r: number }

const AREA_PAD = 22
const CATEGORY_FALLBACK = '#a78bfa'

/** A circle around all of a category's items, centred on their mean, with room for the label. */
function enclose(members: SimNode[]) {
  const x = members.reduce((sum, m) => sum + (m.x ?? 0), 0) / members.length
  const y = members.reduce((sum, m) => sum + (m.y ?? 0), 0) / members.length
  const r = Math.max(...members.map((m) => Math.hypot((m.x ?? 0) - x, (m.y ?? 0) - y) + m.r)) + AREA_PAD
  return { x, y, r: Math.max(r, 40) }
}

/**
 * Pulls each category's items together and nudges everything else out of its circle, so a
 * category reads as an area; an item in two categories settles where their areas overlap.
 */
function forceAreas(groups: { members: SimNode[] }[], others: SimNode[]) {
  return (alpha: number) => {
    for (const { members } of groups) {
      const area = enclose(members)
      for (const m of members) {
        m.vx = (m.vx ?? 0) + (area.x - (m.x ?? 0)) * 0.3 * alpha
        m.vy = (m.vy ?? 0) + (area.y - (m.y ?? 0)) * 0.3 * alpha
      }
      const inside = new Set(members)
      for (const o of others) {
        if (inside.has(o)) continue
        const dx = (o.x ?? 0) - area.x
        const dy = (o.y ?? 0) - area.y
        const d = Math.hypot(dx, dy) || 1
        const overlap = area.r + o.r + 4 - d
        if (overlap <= 0) continue
        o.vx = (o.vx ?? 0) + (dx / d) * overlap * 0.3 * alpha
        o.vy = (o.vy ?? 0) + (dy / d) * overlap * 0.3 * alpha
      }
    }
  }
}

const GAP = 6

/**
 * After the simulation: hard rules the forces only approximate. A node never sits inside a
 * category it doesn't belong to, and categories that share no item don't overlap.
 */
function separate(groups: { members: SimNode[] }[], nodes: SimNode[]) {
  const move = (ns: SimNode[], dx: number, dy: number) => {
    for (const n of ns) {
      n.x = (n.x ?? 0) + dx
      n.y = (n.y ?? 0) + dy
    }
  }
  for (let iteration = 0; iteration < 80; iteration += 1) {
    let moved = false
    const areas = groups.map((g) => ({ ...enclose(g.members), members: new Set(g.members), list: g.members }))
    for (const a of areas) {
      for (const n of nodes) {
        if (a.members.has(n)) continue
        const dx = (n.x ?? 0) - a.x
        const dy = (n.y ?? 0) - a.y
        const d = Math.hypot(dx, dy) || 1
        const overlap = a.r + n.r + GAP - d
        if (overlap <= 0) continue
        // Lone nodes step out; a node held by other categories takes its whole group along.
        const owners = areas.filter((b) => b.members.has(n))
        const group = owners.length > 0 ? [...new Set(owners.flatMap((b) => b.list))].filter((m) => !a.members.has(m)) : [n]
        move(group, (dx / d) * overlap, (dy / d) * overlap)
        moved = true
      }
    }
    for (let i = 0; i < areas.length; i += 1) {
      for (let j = i + 1; j < areas.length; j += 1) {
        const [a, b] = [areas[i], areas[j]]
        if (a.list.some((m) => b.members.has(m))) continue // shared items: overlapping is the point
        const dx = b.x - a.x
        const dy = b.y - a.y
        const d = Math.hypot(dx, dy) || 1
        const overlap = a.r + b.r + GAP - d
        if (overlap <= 0) continue
        move(a.list, (-dx / d) * overlap * 0.5, (-dy / d) * overlap * 0.5)
        move(b.list, (dx / d) * overlap * 0.5, (dy / d) * overlap * 0.5)
        moved = true
      }
    }
    if (!moved) break
  }
}

/** Frame everything, labels included, without zooming in past 1.5×. */
function fit(nodes: SimNode[], areas: Area[], width: number, height: number): ZoomTransform {
  const boxes = [
    ...nodes.map((n) => [(n.x ?? 0) - n.r - 30, (n.y ?? 0) - n.r, (n.x ?? 0) + n.r + 30, (n.y ?? 0) + n.r + 18]),
    ...areas.map((a) => [a.x - a.r, a.y - a.r, a.x + a.r, a.y + a.r]),
  ]
  if (boxes.length === 0) return zoomIdentity
  const [x0, y0, x1, y1] = [0, 1, 2, 3].map((i) => (i < 2 ? Math.min : Math.max)(...boxes.map((b) => b[i])))
  const pad = 16
  const scale = Math.min(1.5, (width - 2 * pad) / (x1 - x0 || 1), (height - 2 * pad) / (y1 - y0 || 1))
  return zoomIdentity.translate(width / 2 - ((x0 + x1) / 2) * scale, height / 2 - ((y0 + y1) / 2) * scale).scale(scale)
}

function layout(graph: FinGraph, width: number, height: number) {
  const shown = graph.nodes.filter((n) => n.type !== 'category')
  const max = Math.max(1, ...shown.map((n) => n.value))
  const nodes: SimNode[] = shown.map((n) => ({ ...n, r: 6 + 18 * Math.sqrt(n.value / max) }))
  const byId = new Map(nodes.map((n) => [n.id, n]))
  const groups = graph.nodes
    .filter((c) => c.type === 'category')
    .map((c) => ({
      category: c,
      members: graph.edges
        .filter((e) => e.type === 'categorized' && e.target === c.id)
        .map((e) => byId.get(e.source))
        .filter((m): m is SimNode => m !== undefined),
    }))
    .filter((g) => g.members.length > 0)
  const edges = graph.edges.filter((e) => e.type !== 'categorized' && byId.has(e.source) && byId.has(e.target)).map((e) => ({ ...e }))
  const sim = forceSimulation(nodes)
    .force(
      'link',
      forceLink<SimNode, (typeof edges)[number]>(edges)
        .id((d) => d.id)
        .distance((e) => (e.type === 'funds' ? 140 : 70))
        .strength(0.3),
    )
    .force('charge', forceManyBody().strength(-180))
    .force('collide', forceCollide<SimNode>().radius((d) => d.r + 14))
    .force('x', forceX(width / 2).strength(0.06))
    .force('y', forceY(height / 2).strength(0.08))
    .force('areas', forceAreas(groups, nodes))
    .stop()
  for (let i = 0; i < 300; i += 1) sim.tick()
  separate(groups, nodes)
  const areas: Area[] = groups.map(({ category, members }) => ({
    id: category.id,
    label: category.label,
    color: groupFill[category.color as GroupColor] ?? CATEGORY_FALLBACK,
    members,
    ...enclose(members),
  }))
  // Bigger areas behind smaller ones, so every area stays visible where they overlap.
  areas.sort((a, b) => b.r - a.r)
  return { nodes, areas, frame: fit(nodes, areas, width, height), edges: edges as unknown as { source: SimNode; target: SimNode; type: string; value: number | null }[] }
}

function CategoryArea({ area }: { area: Area }) {
  return (
    <g role="group" aria-label={`${area.label} category: ${area.members.map((m) => m.label).join(', ')}`}>
      <circle cx={area.x} cy={area.y} r={area.r} fill={area.color} fillOpacity={0.1} stroke={area.color} strokeOpacity={0.45} strokeWidth={1.5} />
      <text x={area.x} y={area.y - area.r + 14} textAnchor="middle" fill={area.color} className="text-[11px] font-medium">
        {area.label}
      </text>
    </g>
  )
}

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

function NodeLink({ node, base, warn }: { node: SimNode; base: string; warn: boolean }) {
  const to = nodeHref(node)
  const href = useHref(to)
  const navigate = useNavigate()
  const color = NODE_COLOR[node.type]
  const name = [node.label, node.type, formatMoney(node.value, base), node.goal_missing && 'removed', warn && 'over-committed']
    .filter(Boolean)
    .join(', ')
  return (
    <a
      href={href}
      aria-label={name}
      onClick={(e) => {
        e.preventDefault()
        navigate(to)
      }}
      className="cursor-pointer outline-none [&:focus-visible_.shape]:stroke-fg"
    >
      <g transform={`translate(${node.x ?? 0},${node.y ?? 0})`}>
      {node.type === 'goal' ? (
        <circle className="shape" r={node.r} fill="none" stroke={color} strokeWidth={3} strokeDasharray={node.goal_missing ? '3 3' : undefined} />
      ) : node.type === 'asset' || node.type === 'liability' ? (
        // A rounded square: something owned or owed, not a flow of money.
        <rect
          className="shape"
          x={-node.r}
          y={-node.r}
          width={node.r * 2}
          height={node.r * 2}
          rx={node.r / 3}
          fill={color}
          fillOpacity={0.25}
          stroke={color}
          strokeWidth={2}
        />
      ) : (
        <circle className="shape" r={node.r} fill={color} fillOpacity={0.85} stroke={warn ? WARN : 'none'} strokeWidth={warn ? 3 : 0} />
      )}
      <text y={node.r + 13} textAnchor="middle" className="fill-fg text-[11px]">
          {node.label}
        </text>
      </g>
    </a>
  )
}

/**
 * Items, goals and assets as a force-directed network; funding edges are as thick as the money.
 * Categories are coloured areas around their items, not nodes. An asset node is sized by what its
 * items bring in or cost in the window, never by what the asset is worth.
 */
export function FinanceNetwork({ graph }: { graph: FinGraph }) {
  const wrapRef = useRef<HTMLDivElement>(null)
  const svgRef = useRef<SVGSVGElement>(null)
  const { width, height } = useElementSize(wrapRef)
  const { nodes, areas, edges, frame } = useMemo(() => layout(graph, width, height), [graph, width, height])
  const [transform, setTransform] = useState<ZoomTransform>(zoomIdentity)
  const maxFund = Math.max(1, ...edges.map((e) => (e.type === 'funds' ? e.value ?? 0 : 0)))
  const warned = new Set([...graph.totals.over_committed, ...graph.nodes.filter((n) => n.over_allocated).map((n) => n.id)])

  useEffect(() => {
    const svg = svgRef.current
    if (!svg) return
    const canvas = select(svg)
    const behavior = zoom<SVGSVGElement, unknown>()
      .extent([
        [0, 0],
        [width, height],
      ])
      .scaleExtent([0.3, 3])
      .on('zoom', (event: D3ZoomEvent<SVGSVGElement, unknown>) => setTransform(event.transform))
    canvas.call(behavior)
    canvas.call(behavior.transform, frame)
    return () => {
      canvas.on('.zoom', null)
    }
  }, [width, height, frame])

  return (
    <div ref={wrapRef} className="h-[60dvh] max-h-[420px] min-h-[280px] w-full overflow-hidden rounded-[10px] border border-border bg-surface">
      <svg ref={svgRef} role="group" aria-label="Money network" width={width} height={height} className="block cursor-grab touch-none">
        <g transform={transform.toString()}>
          {areas.map((a) => (
            <CategoryArea key={a.id} area={a} />
          ))}
          {edges.map((e) => (
            <line
              key={`${e.source.id}-${e.target.id}-${e.type}`}
              x1={e.source.x}
              y1={e.source.y}
              x2={e.target.x}
              y2={e.target.y}
              stroke={e.type === 'funds' ? '#4ade80' : e.type === 'generates' ? NODE_COLOR.asset : '#64748b'}
              strokeOpacity={e.type === 'funds' ? 0.55 : 0.5}
              strokeWidth={e.type === 'funds' ? 1 + (6 * (e.value ?? 0)) / maxFund : 1}
              strokeDasharray={e.type === 'funds' ? undefined : e.type === 'generates' ? '2 4' : '4 4'}
            >
              {e.value !== null && <title>{formatMoney(e.value, graph.base_currency)}</title>}
            </line>
          ))}
          {nodes.map((n) => (
            <NodeLink key={n.id} node={n} base={graph.base_currency} warn={warned.has(n.id)} />
          ))}
        </g>
      </svg>
    </div>
  )
}
