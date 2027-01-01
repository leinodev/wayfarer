import { sankey, sankeyLinkHorizontal, type SankeyLink, type SankeyNode } from 'd3-sankey'
import { useMemo } from 'react'

import type { FinGraph } from './api'
import { flowData, type FlowLink, type FlowNode } from './graphModel'
import { formatMoney } from './money'

const WIDTH = 800
const HEIGHT = 420
const COLOR: Record<FlowNode['kind'], string> = {
  income: '#4ade80',
  expense: '#f87171',
  unallocated: '#94a3b8',
  unfunded: '#fbbf24',
}

type SNode = SankeyNode<FlowNode, FlowLink>
type SLink = SankeyLink<FlowNode, FlowLink>

/** Money flowing from incomes (left) into expenses (right), as a Sankey diagram. */
export function FinanceFlow({ graph }: { graph: FinGraph }) {
  const layout = useMemo(() => {
    const data = flowData(graph)
    if (data.links.length === 0) return null
    return sankey<FlowNode, FlowLink>()
      .nodeId((d) => d.id)
      .nodeWidth(12)
      .nodePadding(14)
      .extent([
        [1, 8],
        [WIDTH - 1, HEIGHT - 8],
      ])({ nodes: data.nodes.map((n) => ({ ...n })), links: data.links.map((l) => ({ ...l })) })
  }, [graph])

  if (!layout) return <p className="text-sm text-fg-muted">No money flows in this window.</p>
  const path = sankeyLinkHorizontal<FlowNode, FlowLink>()
  const label = (n: SNode | string | number) => (typeof n === 'object' ? n.label : String(n))

  return (
    <div className="overflow-x-auto rounded-[10px] border border-border bg-surface">
      <svg role="group" aria-label="Money flow" viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="block min-w-[640px]">
        {layout.links.map((l: SLink, i) => (
          <path
            key={i}
            d={path(l) ?? undefined}
            fill="none"
            stroke={COLOR[(l.source as SNode).kind]}
            strokeOpacity={0.35}
            strokeWidth={Math.max(1, l.width ?? 1)}
          >
            <title>{`${label(l.source)} → ${label(l.target)}: ${formatMoney(l.value, graph.base_currency)}`}</title>
          </path>
        ))}
        {layout.nodes.map((n: SNode) => {
          const left = (n.x0 ?? 0) < WIDTH / 2
          return (
            <g key={n.id}>
              <rect x={n.x0} y={n.y0} width={(n.x1 ?? 0) - (n.x0 ?? 0)} height={Math.max(1, (n.y1 ?? 0) - (n.y0 ?? 0))} fill={COLOR[n.kind]} />
              <text
                x={left ? (n.x1 ?? 0) + 6 : (n.x0 ?? 0) - 6}
                y={((n.y0 ?? 0) + (n.y1 ?? 0)) / 2}
                dy="0.35em"
                textAnchor={left ? 'start' : 'end'}
                className="fill-fg text-[11px]"
              >
                {n.label}
              </text>
            </g>
          )
        })}
      </svg>
    </div>
  )
}
