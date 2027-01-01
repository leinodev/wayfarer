import { Network } from 'lucide-react'
import { useMemo, useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { Card } from '@/components/ui/Card'
import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { EmptyState } from '@/components/ui/EmptyState'
import { controlClass } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { groupSwatch } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'

import { useGraph, type GraphNode } from './api'
import { GraphCanvas } from './GraphCanvas'
import { GraphLegend } from './GraphLegend'
import { filterGraph, goalTitlesOf, GRAPH_LAYERS, matchNodes, nodeHref, type GraphLayer } from './graphModel'

const LAYER_OPTIONS: { value: GraphLayer; label: string }[] = [
  { value: 'goals', label: 'Goals' },
  { value: 'artefacts', label: 'Artefacts' },
  { value: 'both', label: 'Both' },
]

const parseLayer = (raw: string | null): GraphLayer =>
  GRAPH_LAYERS.includes(raw as GraphLayer) ? (raw as GraphLayer) : 'goals'

export function GraphPage() {
  const navigate = useNavigate()
  const [params, setParams] = useSearchParams()
  const focusId = params.get('focus') ?? undefined
  const layer = parseLayer(params.get('layer'))
  const [includeClosed, setIncludeClosed] = useState(false)
  const [hierarchy, setHierarchy] = useState(true)
  const [links, setLinks] = useState(true)
  const [hiddenGroups, setHiddenGroups] = useState<Set<string>>(new Set())
  const [query, setQuery] = useState('')
  const graph = useGraph(includeClosed, layer !== 'goals')
  // While the other layer's data loads, the previous data stays on screen; keep filtering it the old way
  // so there is no frame of, say, an empty Artefacts layer drawn from goal-only data.
  const [shownLayer, setShownLayer] = useState(layer)
  if (!graph.isPlaceholderData && shownLayer !== layer) setShownLayer(layer)
  const goalTitles = useMemo(() => (graph.data ? goalTitlesOf(graph.data) : undefined), [graph.data])

  const setLayer = (next: GraphLayer) =>
    setParams(
      (prev) => {
        const out = new URLSearchParams(prev)
        if (next === 'goals') out.delete('layer')
        else out.set('layer', next)
        return out
      },
      { replace: true },
    )

  const groups = useMemo(() => graph.data?.nodes.filter((n) => n.type === 'group') ?? [], [graph.data])
  const visible = useMemo(() => {
    if (!graph.data) return null
    const shown = hiddenGroups.size > 0 ? new Set(groups.filter((g) => !hiddenGroups.has(g.id)).map((g) => g.id)) : null
    return filterGraph(graph.data, { hierarchy, links, groups: shown, layer: shownLayer })
  }, [graph.data, groups, hierarchy, links, hiddenGroups, shownLayer])
  const highlight = useMemo(() => (visible ? matchNodes(visible, query) : new Set<string>()), [visible, query])

  const toggleGroup = (id: string) =>
    setHiddenGroups((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  const open = (node: GraphNode) =>
    navigate(nodeHref(node))

  return (
    <section className="flex flex-col gap-4">
      <header>
        <h1 id="graph-title" className="text-2xl font-semibold tracking-tight">
          Graph
        </h1>
        <p className="mt-1 text-sm text-fg-muted">How your goals, and the work behind them, connect.</p>
      </header>

      {graph.isPending ? (
        <Spinner />
      ) : graph.isError || !visible ? (
        <EmptyState icon={Network} title="Couldn't load the graph" description="Please try again in a moment." />
      ) : graph.data.nodes.length === 0 ? (
        <EmptyState
          icon={Network}
          title="Nothing to connect yet"
          description="Create a group and a few goals, then link the ones that belong together."
          action={
            <Link to="/goals" className="text-sm font-medium text-green-400 hover:text-green-300">
              Go to goals
            </Link>
          }
        />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-x-5 gap-y-3">
            <SegmentedControl
              name="graph-layer"
              legend="Layer"
              hideLegend
              options={LAYER_OPTIONS}
              value={layer}
              onChange={setLayer}
            />
            <input
              type="search"
              aria-label={layer === 'goals' ? 'Search goals' : 'Search goals and artefacts'}
              placeholder={layer === 'goals' ? 'Search goals…' : 'Search goals and artefacts…'}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              className={cn(controlClass, 'w-full sm:w-64')}
            />
            <Toggle label="Hierarchy" checked={hierarchy} onChange={setHierarchy} />
            <Toggle label="Links" checked={links} onChange={setLinks} />
            <Toggle label="Show completed" checked={includeClosed} onChange={setIncludeClosed} />
          </div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div role="group" aria-label="Groups" className="flex flex-wrap gap-1.5">
              {groups.map((g) => (
                <button
                  key={g.id}
                  type="button"
                  aria-pressed={!hiddenGroups.has(g.id)}
                  onClick={() => toggleGroup(g.id)}
                  className={cn(
                    'flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs transition-colors',
                    hiddenGroups.has(g.id)
                      ? 'border-border text-fg-faint hover:text-fg-muted'
                      : 'border-border-strong bg-surface-2 text-fg',
                  )}
                >
                  <span aria-hidden className={cn('size-2 rounded-full', groupSwatch[g.color], hiddenGroups.has(g.id) && 'opacity-40')} />
                  {g.label}
                </button>
              ))}
            </div>
            <GraphLegend layer={shownLayer} />
          </div>
          <Card className="h-[calc(100dvh-20rem)] min-h-[320px] sm:min-h-[420px] overflow-hidden p-0!">
            <GraphCanvas
              graph={visible}
              labelledBy="graph-title"
              focusId={focusId}
              highlight={highlight}
              goalTitles={goalTitles}
              onOpen={open}
            />
          </Card>
          <p className="text-xs text-fg-muted">
            Drag to pan, scroll to zoom, drag a node to move it. Hover or focus a node to see its connections.
          </p>
        </>
      )}
    </section>
  )
}

function Toggle({ label, checked, onChange }: { label: string; checked: boolean; onChange: (checked: boolean) => void }) {
  return (
    <label className="flex cursor-pointer items-center gap-2 text-sm text-fg-muted">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="size-4 accent-green-500"
      />
      {label}
    </label>
  )
}
