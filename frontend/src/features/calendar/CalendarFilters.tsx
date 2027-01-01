import { ChevronDown } from 'lucide-react'
import { useId, useState } from 'react'

import type { Schemas } from '@/api/client'
import { KINDS, PRIORITIES } from '@/features/goals/goalMeta'
import { groupSwatch } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'

import type { CalendarFilters as Filters } from './calendarModel'
import type { FilterPatch } from './useCalendarParams'
import type { Topic } from './viewProps'

type GoalStatus = Schemas['GoalStatus']

const STATUSES: { value: GoalStatus; label: string }[] = [
  { value: 'active', label: 'Active' },
  { value: 'paused', label: 'Paused' },
  { value: 'blocked', label: 'Blocked' },
  { value: 'completed', label: 'Completed' },
  { value: 'cancelled', label: 'Cancelled' },
  { value: 'failed', label: 'Failed' },
]

const chip = (on: boolean) =>
  cn(
    'flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs transition-colors',
    on ? 'border-border-strong bg-surface-2 text-fg' : 'border-border text-fg-faint hover:text-fg-muted',
  )

function toggle<T>(set: ReadonlySet<T>, value: T): Set<T> {
  const next = new Set(set)
  if (next.has(value)) next.delete(value)
  else next.add(value)
  return next
}

/** Toggle within an "all by default" set: null means everything; an all-selected set collapses back to null. */
function toggleAll<T>(current: ReadonlySet<T> | null, all: T[], value: T): Set<T> | null {
  const next = toggle(current ?? new Set(all), value)
  return next.size === all.length ? null : next
}

export function CalendarFilters({
  topics,
  tags,
  filters,
  filtered,
  onChange,
  onClear,
  layerOptions = [],
  layers = new Set<string>(),
  onLayers,
}: {
  topics: Map<string, Topic>
  tags: string[]
  filters: Filters
  filtered: boolean
  onChange: (patch: FilterPatch) => void
  onClear: () => void
  /** Calendar layers offered by enabled modules; no group is drawn when there are none. */
  layerOptions?: { id: string; label: string }[]
  layers?: ReadonlySet<string>
  onLayers?: (ids: Set<string>) => void
}) {
  const [more, setMore] = useState(false)
  const panelId = useId()
  const topicIds = [...topics.keys()]

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-1.5">
        <div role="group" aria-label="Topics" className="flex flex-wrap gap-1.5">
          {[...topics].map(([id, t]) => {
            const on = filters.topics === null || filters.topics.has(id)
            return (
              <button
                key={id}
                type="button"
                aria-pressed={on}
                onClick={() => onChange({ topics: toggleAll(filters.topics, topicIds, id) })}
                className={chip(on)}
              >
                <span aria-hidden className={cn('size-2 rounded-full', groupSwatch[t.color], !on && 'opacity-40')} />
                {t.name}
              </button>
            )
          })}
        </div>
        {tags.length > 0 && (
          <div role="group" aria-label="Tags" className="flex flex-wrap gap-1.5">
            {tags.map((tag) => {
              const on = filters.tags.has(tag)
              return (
                <button
                  key={tag}
                  type="button"
                  aria-pressed={on}
                  onClick={() => onChange({ tags: toggle(filters.tags, tag) })}
                  className={chip(on)}
                >
                  #{tag}
                </button>
              )
            })}
          </div>
        )}
        {layerOptions.length > 0 && (
          <div role="group" aria-label="Layers" className="flex flex-wrap gap-1.5">
            {layerOptions.map((o) => {
              const on = layers.has(o.id)
              return (
                <button
                  key={o.id}
                  type="button"
                  aria-pressed={on}
                  onClick={() => onLayers?.(toggle(layers, o.id))}
                  className={chip(on)}
                >
                  {o.label}
                </button>
              )
            })}
          </div>
        )}
        <button
          type="button"
          aria-expanded={more}
          aria-controls={panelId}
          onClick={() => setMore((m) => !m)}
          className="flex items-center gap-1 rounded-full px-2.5 py-1 text-xs text-fg-muted hover:text-fg"
        >
          More filters
          <ChevronDown aria-hidden className={cn('size-3.5 transition-transform', more && 'rotate-180')} />
        </button>
        {filtered && (
          <button type="button" onClick={onClear} className="rounded-full px-2.5 py-1 text-xs font-medium text-green-400 hover:text-green-300">
            Clear filters
          </button>
        )}
      </div>
      {more && (
        <div id={panelId} className="flex flex-wrap gap-x-8 gap-y-3 rounded-[10px] border border-border bg-surface p-3">
          <CheckGroup
            legend="Kind"
            options={KINDS.map((k) => ({ value: k.value, label: k.label }))}
            isOn={(v) => filters.kinds === null || filters.kinds.has(v)}
            onToggle={(v) => onChange({ kinds: toggleAll(filters.kinds, KINDS.map((k) => k.value), v) })}
          />
          <CheckGroup
            legend="Status"
            options={STATUSES}
            isOn={(v) => filters.statuses.has(v)}
            onToggle={(v) => onChange({ statuses: toggle(filters.statuses, v) })}
          />
          <CheckGroup
            legend="Priority"
            options={PRIORITIES.map((p) => ({ value: String(p.value), label: p.label }))}
            isOn={(v) => filters.priorities === null || filters.priorities.has(Number(v))}
            onToggle={(v) =>
              onChange({ priorities: toggleAll(filters.priorities, PRIORITIES.map((p) => p.value), Number(v)) })
            }
          />
        </div>
      )}
    </div>
  )
}

function CheckGroup<T extends string>({
  legend,
  options,
  isOn,
  onToggle,
}: {
  legend: string
  options: { value: T; label: string }[]
  isOn: (v: T) => boolean
  onToggle: (v: T) => void
}) {
  return (
    <fieldset className="flex flex-col gap-1.5">
      <legend className="mb-1 text-xs font-semibold text-fg-muted">{legend}</legend>
      {options.map((o) => (
        <label key={o.value} className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={isOn(o.value)} onChange={() => onToggle(o.value)} className="accent-green-500" />
          {o.label}
        </label>
      ))}
    </fieldset>
  )
}
