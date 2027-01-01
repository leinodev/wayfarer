import type { Schemas } from '@/api/client'
import { COLORS } from '@/components/charts/chartTheme'

import type { Link } from './api'

export type LinkKind = Schemas['LinkKind']

/** How each link kind reads from either end, and how it is drawn in the graph. */
export const LINK_KINDS: {
  value: LinkKind
  label: string
  outgoing: string
  incoming: string
  color: string
  dashed: boolean
  directed: boolean
}[] = [
  { value: 'blocks', label: 'Blocks', outgoing: 'blocks', incoming: 'is blocked by', color: COLORS.red, dashed: false, directed: true },
  { value: 'leads_to', label: 'Leads to', outgoing: 'leads to', incoming: 'follows from', color: COLORS.sky, dashed: false, directed: true },
  { value: 'supports', label: 'Supports', outgoing: 'supports', incoming: 'is supported by', color: COLORS.green, dashed: false, directed: true },
  { value: 'related', label: 'Related', outgoing: 'is related to', incoming: 'is related to', color: COLORS.axis, dashed: true, directed: false },
]

/** Group → goal and parent → subtask edges: quiet, structural. */
export const HIERARCHY_EDGE_COLOR = COLORS.gridStrong

/** [[wikilinks]] between artefacts: bright, so the shadow graph's own links stand out. */
export const WIKILINK_EDGE_COLOR = COLORS.ink

export const isLinkKind = (type: string): type is LinkKind => LINK_KINDS.some((k) => k.value === type)

export const linkMeta = (kind: LinkKind) => LINK_KINDS.find((k) => k.value === kind) ?? LINK_KINDS[3]

/** The link read from this goal: "supports …", "is blocked by …". */
export const linkPhrase = (link: Link) =>
  link.direction === 'incoming' ? linkMeta(link.kind).incoming : linkMeta(link.kind).outgoing
