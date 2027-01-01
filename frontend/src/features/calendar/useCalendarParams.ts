import { isValid } from 'date-fns'
import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router'

import type { Schemas } from '@/api/client'
import { useToday } from '@/features/auth/api'
import { parseISODate } from '@/lib/dates'

import { CALENDAR_VIEWS, TIMELINE_ZOOMS, type CalendarView, type TimelineZoom } from './calendarDates'
import { DEFAULT_STATUSES, type CalendarFilters, type RowGrouping } from './calendarModel'

type GoalKind = Schemas['GoalKind']
type GoalStatus = Schemas['GoalStatus']

const KINDS: GoalKind[] = ['target', 'habit', 'milestone']
const STATUSES: GoalStatus[] = ['active', 'paused', 'blocked', 'completed', 'cancelled', 'failed']
const GROUPINGS: RowGrouping[] = ['topic', 'tag', 'none']
const FILTER_KEYS = ['topics', 'tags', 'kinds', 'statuses', 'prio'] as const

const isDate = (v: string | null): v is string => !!v && /^\d{4}-\d{2}-\d{2}$/.test(v) && isValid(parseISODate(v))
const oneOf = <T extends string>(values: readonly T[], v: string | null, fallback: T): T =>
  values.includes(v as T) ? (v as T) : fallback
const list = (raw: string | null) => (raw ? raw.split(',').filter(Boolean) : null)

export type FilterPatch = Partial<{ [K in keyof CalendarFilters]: CalendarFilters[K] }>

/**
 * Calendar state lives in the URL so views and filters survive reloads and can be shared.
 * Filter changes replace the history entry; moving through time or views pushes one, so Back steps back.
 */
export function useCalendarParams() {
  const [params, setParams] = useSearchParams()
  const today = useToday()

  const view = oneOf(CALENDAR_VIEWS, params.get('view'), 'month')
  const rawDate = params.get('date')
  const date = isDate(rawDate) ? rawDate : today
  const zoom = oneOf<TimelineZoom>(TIMELINE_ZOOMS, params.get('zoom'), 'quarter')
  const by = oneOf(GROUPINGS, params.get('by'), 'topic')

  const [topics, tags, kinds, statuses, prio] = FILTER_KEYS.map((k) => params.get(k))
  const filters = useMemo<CalendarFilters>(() => {
    const kindList = list(kinds)?.filter((k): k is GoalKind => KINDS.includes(k as GoalKind))
    const statusList = list(statuses)?.filter((s): s is GoalStatus => STATUSES.includes(s as GoalStatus))
    const prioList = list(prio)?.map(Number).filter((p) => Number.isInteger(p) && p >= 1 && p <= 5)
    return {
      topics: topics === null ? null : new Set(list(topics) ?? []),
      tags: new Set(list(tags) ?? []),
      kinds: kindList?.length ? new Set(kindList) : null,
      statuses: statusList?.length ? new Set(statusList) : new Set(DEFAULT_STATUSES),
      priorities: prioList?.length ? new Set(prioList) : null,
    }
  }, [topics, tags, kinds, statuses, prio])

  const filtered = FILTER_KEYS.some((k) => params.has(k))

  // Module layers the user switched on. Ids of modules that are off are ignored by the page.
  const layerParam = params.get('layers')
  const layers = useMemo(() => new Set(list(layerParam) ?? []), [layerParam])
  const setLayers = useCallback(
    (ids: Iterable<string>) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          const value = [...ids].join(',')
          if (value) next.set('layers', value)
          else next.delete('layers')
          return next
        },
        { replace: true },
      )
    },
    [setParams],
  )

  const setFilters = useCallback(
    (patch: FilterPatch) => {
      setParams(
        (prev) => {
          const next = new URLSearchParams(prev)
          const write = (key: string, values: Iterable<string | number> | null) => {
            if (values === null) next.delete(key)
            else next.set(key, [...values].join(','))
          }
          if ('topics' in patch) write('topics', patch.topics ?? null)
          if ('tags' in patch) write('tags', patch.tags?.size ? patch.tags : null)
          if ('kinds' in patch) write('kinds', patch.kinds ?? null)
          if ('statuses' in patch) write('statuses', patch.statuses ?? null)
          if ('priorities' in patch) write('prio', patch.priorities ?? null)
          return next
        },
        { replace: true },
      )
    },
    [setParams],
  )

  const clearFilters = useCallback(() => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const k of FILTER_KEYS) next.delete(k)
        return next
      },
      { replace: true },
    )
  }, [setParams])

  const go = useCallback(
    (to: { view?: CalendarView; date?: string; zoom?: TimelineZoom; by?: RowGrouping }) => {
      setParams((prev) => {
        const next = new URLSearchParams(prev)
        for (const [k, v] of Object.entries(to)) if (v) next.set(k, v)
        return next
      })
    },
    [setParams],
  )

  return { view, date, zoom, by, today, filters, filtered, setFilters, clearFilters, go, layers, setLayers }
}
