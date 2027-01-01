import { useId, useMemo, useState } from 'react'
import { Link, useNavigate } from 'react-router'

import { Card } from '@/components/ui/Card'

import { useGraph, type GraphNode } from './api'
import { GraphCanvas } from './GraphCanvas'
import { goalTitlesOf, groupNamesOf, neighbourhood, nodeHref } from './graphModel'

/**
 * A node and everything one step away from it, like Obsidian's local graph.
 * Goal mode can add the goal's artefacts; artefact mode shows its goal, links and related artefacts.
 */
export function LocalGraph({
  focusId,
  mode = 'goal',
  hasArtefacts = false,
}: {
  focusId: string
  mode?: 'goal' | 'artefact'
  /** Goal mode: offer "Show artefacts" (the goal has some). */
  hasArtefacts?: boolean
}) {
  const headingId = useId()
  const navigate = useNavigate()
  const [showArtefacts, setShowArtefacts] = useState(false)
  const withArtefacts = mode === 'artefact' || showArtefacts
  // Closed goals included, so a completed parent still shows where this goal belongs.
  const graph = useGraph(true, withArtefacts)
  const local = useMemo(() => (graph.data ? neighbourhood(graph.data, focusId) : null), [graph.data, focusId])
  const groupNames = useMemo(() => (graph.data ? groupNamesOf(graph.data) : undefined), [graph.data])
  const goalTitles = useMemo(() => (graph.data ? goalTitlesOf(graph.data) : undefined), [graph.data])
  const offerToggle = mode === 'goal' && hasArtefacts
  if (!local || (local.nodes.length <= 1 && !offerToggle)) return null

  const open = (node: GraphNode) => navigate(nodeHref(node))
  const href = withArtefacts ? `/graph?layer=both&focus=${focusId}` : `/graph?focus=${focusId}`
  return (
    <section aria-labelledby={headingId}>
      <Card className="flex flex-col gap-2 p-0!">
        <div className="flex flex-wrap items-center justify-between gap-3 px-5 pt-4">
          <h2 id={headingId} className="text-sm font-medium text-fg-muted">
            Local graph
          </h2>
          <div className="flex items-center gap-3">
            {offerToggle && (
              <label className="flex cursor-pointer items-center gap-1.5 text-xs text-fg-muted">
                <input
                  type="checkbox"
                  checked={showArtefacts}
                  onChange={(e) => setShowArtefacts(e.target.checked)}
                  className="size-3.5 accent-green-500"
                />
                Show artefacts
              </label>
            )}
            <Link to={href} className="text-xs font-medium text-green-400 hover:text-green-300">
              Open in graph
            </Link>
          </div>
        </div>
        <div className="h-64">
          <GraphCanvas
            graph={local}
            labelledBy={headingId}
            focusId={focusId}
            groupNames={groupNames}
            goalTitles={goalTitles}
            onOpen={open}
            compact
          />
        </div>
      </Card>
    </section>
  )
}
