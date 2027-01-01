import { HIERARCHY_EDGE_COLOR, LINK_KINDS, WIKILINK_EDGE_COLOR } from '@/features/goals/linkMeta'

import type { GraphLayer } from './graphModel'

type Item = { key: string; label: string; color: string; dash?: string; directed: boolean }

const GOAL_ITEMS: Item[] = [
  { key: 'hierarchy', label: 'Contains / subtask', color: HIERARCHY_EDGE_COLOR, directed: false },
  ...LINK_KINDS.map((k) => ({ key: k.value, label: k.label, color: k.color, dash: k.dashed ? '3 3' : undefined, directed: k.directed })),
]

const ARTEFACT_ITEMS: Item[] = [
  { key: 'attached', label: 'Artefact of', color: HIERARCHY_EDGE_COLOR, dash: '2 3', directed: false },
  { key: 'derived', label: 'Related through goals', color: LINK_KINDS[2].color, dash: '1 3', directed: false },
  { key: 'wikilink', label: '[[Link]]', color: WIKILINK_EDGE_COLOR, directed: true },
]

/** What each node shape and edge style means. */
export function GraphLegend({ layer = 'goals' }: { layer?: GraphLayer }) {
  const items = layer === 'goals' ? GOAL_ITEMS : layer === 'artefacts' ? ARTEFACT_ITEMS.slice(1) : [...GOAL_ITEMS, ...ARTEFACT_ITEMS]
  return (
    <ul aria-label="Legend" className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-fg-muted">
      {layer !== 'goals' && (
        <>
          {layer === 'both' && (
            <li className="flex items-center gap-1.5">
              <svg aria-hidden width="10" height="10" viewBox="0 0 10 10">
                <circle cx="5" cy="5" r="4.5" fill={HIERARCHY_EDGE_COLOR} />
              </svg>
              Goal
            </li>
          )}
          <li className="flex items-center gap-1.5">
            <svg aria-hidden width="10" height="10" viewBox="0 0 10 10">
              <rect x="1" y="1" width="8" height="8" rx="1.5" fill={WIKILINK_EDGE_COLOR} fillOpacity="0.55" stroke={WIKILINK_EDGE_COLOR} />
            </svg>
            Artefact
          </li>
        </>
      )}
      {items.map((item) => (
        <li key={item.key} className="flex items-center gap-1.5">
          <svg aria-hidden width="22" height="8" viewBox="0 0 22 8">
            <line
              x1="1"
              y1="4"
              x2={item.directed ? 16 : 21}
              y2="4"
              stroke={item.color}
              strokeWidth="1.5"
              strokeDasharray={item.dash}
            />
            {item.directed && <path d="M15,0.5 L21,4 L15,7.5 z" fill={item.color} />}
          </svg>
          {item.label}
        </li>
      ))}
    </ul>
  )
}
