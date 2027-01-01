import { keepPreviousData, useQueries } from '@tanstack/react-query'
import { CalendarDays, ChevronLeft, ChevronRight } from 'lucide-react'
import { useEffect, useMemo, useState, type ReactNode } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/EmptyState'
import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { Spinner } from '@/components/ui/Spinner'
import { useGroups } from '@/features/groups/api'
import type { ExtraLayer } from '@/modules/types'
import { loadManifest, useModules } from '@/modules/useModules'

import { useCalendar, type CalendarGoal } from './api'
import { step, viewTitle, visibleRange, type CalendarView, type TimelineZoom } from './calendarDates'
import { CalendarFilters } from './CalendarFilters'
import { applyFilters, tagsOf, type RowGrouping } from './calendarModel'
import { DayView } from './DayView'
import { GoalPopover } from './GoalPopover'
import { MonthView } from './MonthView'
import { TimelineView } from './TimelineView'
import { useCalendarParams } from './useCalendarParams'
import type { Topic, ViewProps } from './viewProps'
import { WeekView } from './WeekView'
import { YearView } from './YearView'

const VIEW_OPTIONS: { value: CalendarView; label: string }[] = [
  { value: 'month', label: 'Month' },
  { value: 'week', label: 'Week' },
  { value: 'day', label: 'Day' },
  { value: 'timeline', label: 'Timeline' },
  { value: 'year', label: 'Year' },
]
const VIEW_KEYS: Record<string, CalendarView> = { m: 'month', w: 'week', d: 'day', l: 'timeline', y: 'year' }
const ZOOM_OPTIONS: { value: TimelineZoom; label: string }[] = [
  { value: 'month', label: 'Month' },
  { value: 'quarter', label: 'Quarter' },
  { value: 'year', label: 'Year' },
]
const ROW_OPTIONS: { value: RowGrouping; label: string }[] = [
  { value: 'topic', label: 'Topic' },
  { value: 'tag', label: 'Tag' },
  { value: 'none', label: 'None' },
]
const STEP_UNIT: Record<CalendarView, string> = { month: 'month', week: 'week', day: 'day', timeline: 'period', year: 'year' }

const VIEWS: Record<CalendarView, (p: ViewProps) => ReactNode> = {
  month: MonthView,
  week: WeekView,
  day: DayView,
  timeline: TimelineView,
  year: YearView,
}

/** Keys typed into a field, with a modifier, or while a dialog is open are not shortcuts. */
function isShortcut(e: KeyboardEvent): boolean {
  if (e.metaKey || e.ctrlKey || e.altKey) return false
  const target = e.target as HTMLElement | null
  if (target?.closest('input, textarea, select, [contenteditable="true"]')) return false
  return !document.querySelector('[role="dialog"]')
}

/** Calendar layers of enabled modules, and the entries of the ones switched on. */
function useModuleLayers(active: ReadonlySet<string>, from: string, to: string) {
  const modules = useModules()
  const manifests = useQueries({
    queries: modules.map((m) => ({
      queryKey: ['module', m.id, 'manifest'],
      queryFn: () => loadManifest(m.id),
      staleTime: Infinity,
      structuralSharing: false,
    })),
  })
  const options = modules.flatMap((m, i) => {
    const layer = manifests[i]?.data?.calendarLayer
    return layer ? [{ id: m.id, label: layer.label }] : []
  })
  const shown = options.filter((o) => active.has(o.id))
  const results = useQueries({
    queries: shown.map((o) => ({
      queryKey: ['module', o.id, 'calendar', from, to],
      queryFn: async () => (await loadManifest(o.id)).calendarLayer!.fetch(from, to),
      placeholderData: keepPreviousData,
    })),
  })
  const extras: ExtraLayer[] = shown.map((o, i) => ({ ...o, extras: results[i]?.data ?? [] }))
  const failed = shown.filter((_, i) => results[i]?.isError)
  return { options, extras, failed }
}

export function CalendarPage() {
  const { view, date, zoom, by, today, filters, filtered, setFilters, clearFilters, go, layers, setLayers } =
    useCalendarParams()
  const range = visibleRange(view, date, zoom)
  const moduleLayers = useModuleLayers(layers, range.from, range.to)
  const groups = useGroups()
  const calendar = useCalendar(range.from, range.to)
  const [selected, setSelected] = useState<CalendarGoal | null>(null)

  const topics = useMemo(
    () =>
      new Map<string, Topic>(
        (groups.data ?? []).filter((g) => !g.archived_at).map((g) => [g.id, { name: g.name, color: g.color }]),
      ),
    [groups.data],
  )
  const visible = useMemo(() => (calendar.data ? applyFilters(calendar.data, filters) : null), [calendar.data, filters])
  const tags = useMemo(() => tagsOf(calendar.data?.goals ?? []), [calendar.data])

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!isShortcut(e)) return
      if (e.key === 'ArrowLeft' || e.key === 'ArrowRight') go({ date: step(view, date, zoom, e.key === 'ArrowLeft' ? -1 : 1) })
      else if (e.key === 't') go({ date: today })
      else if (VIEW_KEYS[e.key]) go({ view: VIEW_KEYS[e.key] })
      else return
      e.preventDefault()
    }
    document.addEventListener('keydown', onKey)
    return () => document.removeEventListener('keydown', onKey)
  }, [go, view, date, zoom, today])

  const unit = STEP_UNIT[view]
  const View = VIEWS[view]

  return (
    <section className="flex flex-col gap-4">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Calendar</h1>
        <p className="mt-1 text-sm text-fg-muted">Everything with a date, in one place.</p>
      </header>

      {groups.isPending ? (
        <Spinner />
      ) : groups.data?.length === 0 ? (
        <EmptyState
          icon={CalendarDays}
          title="Nothing on the calendar yet"
          description="Create a topic and give your goals a start date or deadline to see them here."
          action={
            <Link to="/goals" className="text-sm font-medium text-green-400 hover:text-green-300">
              Go to goals
            </Link>
          }
        />
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-3">
            <SegmentedControl
              name="calendar-view"
              legend="View"
              hideLegend
              options={VIEW_OPTIONS}
              value={view}
              onChange={(v) => go({ view: v })}
            />
            <div className="flex items-center gap-1">
              <Button size="sm" variant="ghost" aria-label={`Previous ${unit}`} onClick={() => go({ date: step(view, date, zoom, -1) })}>
                <ChevronLeft aria-hidden className="size-4" />
              </Button>
              <Button size="sm" variant="secondary" onClick={() => go({ date: today })}>
                Today
              </Button>
              <Button size="sm" variant="ghost" aria-label={`Next ${unit}`} onClick={() => go({ date: step(view, date, zoom, 1) })}>
                <ChevronRight aria-hidden className="size-4" />
              </Button>
            </div>
            <h2 aria-live="polite" className="text-lg font-semibold tracking-tight">
              {viewTitle(view, date, zoom)}
            </h2>
            {calendar.isFetching && calendar.data && <Spinner />}
          </div>

          <CalendarFilters
            topics={topics}
            tags={tags}
            filters={filters}
            filtered={filtered}
            onChange={setFilters}
            onClear={clearFilters}
            layerOptions={moduleLayers.options}
            layers={layers}
            onLayers={setLayers}
          />
          {moduleLayers.failed.map((o) => (
            <p key={o.id} className="text-xs text-fg-muted">
              {o.label} layer couldn't load.
            </p>
          ))}

          {view === 'timeline' && (
            <div className="flex flex-wrap gap-x-6 gap-y-2">
              <SegmentedControl name="calendar-rows" legend="Rows" options={ROW_OPTIONS} value={by} onChange={(v) => go({ by: v })} />
              <SegmentedControl name="calendar-zoom" legend="Zoom" options={ZOOM_OPTIONS} value={zoom} onChange={(v) => go({ zoom: v })} />
            </div>
          )}

          {calendar.isPending ? (
            <Spinner />
          ) : calendar.isError || !visible ? (
            <EmptyState icon={CalendarDays} title="Couldn't load the calendar" description="Please try again in a moment." />
          ) : (
            <>
              {calendar.data.goals.length > 0 && visible.goals.length === 0 && (
                <div className="flex flex-wrap items-center gap-3 rounded-[10px] border border-dashed border-border px-4 py-3 text-sm text-fg-muted">
                  No goals match these filters
                  <Button size="sm" variant="secondary" onClick={clearFilters}>
                    Clear filters
                  </Button>
                </div>
              )}
              <View
                cal={visible}
                date={date}
                today={today}
                zoom={zoom}
                by={by}
                topics={topics}
                onOpenGoal={setSelected}
                onOpenDay={(d) => go({ view: 'day', date: d })}
                onOpenMonth={(d) => go({ view: 'month', date: d })}
                extras={moduleLayers.extras}
              />
            </>
          )}
        </>
      )}
      {selected && (
        <GoalPopover goal={selected} topic={topics.get(selected.group_id)} today={today} onClose={() => setSelected(null)} />
      )}
    </section>
  )
}
