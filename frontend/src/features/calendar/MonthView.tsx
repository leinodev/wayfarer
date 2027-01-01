import { format } from 'date-fns'
import { CheckCircle2, Flag, Play } from 'lucide-react'

import { groupSwatch } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'
import { parseISODate } from '@/lib/dates'

import type { CalendarGoal } from './api'
import { monthGrid } from './calendarDates'
import { crunchWeeks, eventsByDay, weekLanes, type DayEvents } from './calendarModel'
import { plural } from './calendarText'
import { ExtraChip } from './extras'
import { extrasOn } from './extrasModel'
import { MonthBar } from './GoalBar'
import type { ViewProps } from './viewProps'

const LANES = 3
const LANE_PX = 22
const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const MAX_DOTS = 4
const MAX_EXTRAS = 2

function dayLabel(day: string, ev: DayEvents | undefined): string {
  const name = format(parseISODate(day), 'EEEE, MMMM d, yyyy')
  if (!ev) return name
  const logged = new Set(ev.activity.map((a) => a.goal.id)).size
  const parts = [
    ev.deadlines.length && plural(ev.deadlines.length, 'deadline'),
    ev.completions.length && `${ev.completions.length} completed`,
    ev.starts.length && `${ev.starts.length} starting`,
    logged && `${plural(logged, 'goal')} logged`,
  ].filter(Boolean)
  return parts.length ? `${name}: ${parts.join(', ')}` : name
}

export function MonthView({ cal, date, today, topics, onOpenGoal, onOpenDay, extras = [] }: ViewProps) {
  const weeks = monthGrid(date)
  const month = parseISODate(date).getMonth()
  const events = eventsByDay(cal)
  const crunch = crunchWeeks(cal.goals)
  const topicOf = (g: CalendarGoal) => topics.get(g.group_id)

  return (
    <div className="overflow-hidden rounded-[10px] border border-border">
      <div aria-hidden className="grid grid-cols-7 border-b border-border bg-surface text-xs text-fg-faint">
        {WEEKDAYS.map((d) => (
          <div key={d} className="px-2 py-1.5">
            {d}
          </div>
        ))}
      </div>
      {weeks.map((week) => {
        const lanes = weekLanes(cal.goals, week)
        const shown = lanes.filter((l) => l.lane < LANES)
        const deadlines = crunch.get(week[0])
        return (
          <div
            key={week[0]}
            className={cn('relative grid grid-cols-7 border-b border-border last:border-b-0', deadlines && 'border-l-2 border-l-amber-400')}
          >
            {deadlines && <span className="sr-only">Crunch week: {plural(deadlines, 'deadline')}</span>}
            {week.map((day, col) => {
              const ev = events.get(day)
              const hidden = lanes.filter((l) => l.lane >= LANES && l.startCol <= col && col <= l.endCol).length
              const outside = parseISODate(day).getMonth() !== month
              const barred = new Set(lanes.map((l) => l.goal.id))
              const dots = [...new Map((ev?.activity ?? []).map((a) => [a.goal.id, a.goal])).values()]
              const dayExtras = extrasOn(extras, day)
              const moreExtras = dayExtras.slice(MAX_EXTRAS)
              const moreLabel = new Set(moreExtras.map((x) => x.layer)).size === 1 ? moreExtras[0].layer : 'entries'
              return (
                <div
                  key={day}
                  className={cn('flex min-h-24 flex-col border-r border-border p-1 last:border-r-0 sm:min-h-32', outside && 'bg-surface/40')}
                >
                  <button
                    type="button"
                    aria-label={dayLabel(day, ev)}
                    aria-current={day === today ? 'date' : undefined}
                    onClick={() => onOpenDay(day)}
                    className={cn(
                      'grid size-6 place-items-center self-start rounded-full text-xs hover:bg-surface-3',
                      // One text colour only: two utilities would let CSS order pick the muted one.
                      day === today
                        ? 'bg-green-500 font-semibold text-bg hover:bg-green-400'
                        : outside
                          ? 'text-fg-faint'
                          : 'text-fg-muted',
                    )}
                  >
                    {parseISODate(day).getDate()}
                  </button>
                  <div className="hidden sm:block" style={{ height: Math.min(LANES, lanes.length ? Math.max(...shown.map((l) => l.lane)) + 1 : 0) * LANE_PX }} />
                  <div className="mt-auto hidden flex-col gap-0.5 text-[11px] sm:flex">
                    {hidden > 0 && (
                      <button
                        type="button"
                        onClick={() => onOpenDay(day)}
                        aria-label={`${hidden} more on ${format(parseISODate(day), 'EEEE, MMMM d')}`}
                        className="self-start rounded px-1 text-fg-muted hover:bg-surface-3 hover:text-fg"
                      >
                        +{hidden} more
                      </button>
                    )}
                    {ev?.deadlines.map((g) => (
                      <span key={`d-${g.id}`} className={cn('flex items-center gap-1 truncate', g.overdue_days > 0 ? 'text-red-300' : 'text-fg-muted')}>
                        <Flag aria-hidden className="size-3 shrink-0" />
                        <span className="truncate">{g.title}</span>
                      </span>
                    ))}
                    {ev?.completions.map((g) => (
                      <span key={`c-${g.id}`} className="flex items-center gap-1 truncate text-green-300">
                        <CheckCircle2 aria-hidden className="size-3 shrink-0" />
                        <span className="truncate">{g.title}</span>
                      </span>
                    ))}
                    {ev?.starts
                      .filter((g) => !barred.has(g.id))
                      .map((g) => (
                        <span key={`s-${g.id}`} className="flex items-center gap-1 truncate text-fg-muted">
                          <Play aria-hidden className="size-3 shrink-0" />
                          <span className="truncate">{g.title}</span>
                        </span>
                      ))}
                    {dayExtras.slice(0, MAX_EXTRAS).map(({ extra }) => (
                      <ExtraChip key={`x-${extra.id}`} extra={extra} />
                    ))}
                    {moreExtras.length > 0 && (
                      <button
                        type="button"
                        onClick={() => onOpenDay(day)}
                        aria-label={`${moreExtras.length} more ${moreLabel} on ${format(parseISODate(day), 'EEEE, MMMM d')}`}
                        className="self-start rounded px-1 text-fg-muted hover:bg-surface-3 hover:text-fg"
                      >
                        +{moreExtras.length} more
                      </button>
                    )}
                  </div>
                  {dots.length > 0 && (
                    <div aria-hidden className="mt-1 flex items-center gap-0.5">
                      {dots.slice(0, MAX_DOTS).map((g) => {
                        const t = topicOf(g)
                        return <span key={g.id} className={cn('size-1.5 rounded-full', t ? groupSwatch[t.color] : 'bg-slate')} />
                      })}
                      {dots.length > MAX_DOTS && <span className="text-[10px] text-fg-faint">+{dots.length - MAX_DOTS}</span>}
                    </div>
                  )}
                </div>
              )
            })}
            {/* Bars float over the day cells; only the bars themselves take clicks. */}
            <div className="pointer-events-none absolute inset-x-0 top-8 hidden sm:block">
              {shown.map((l) => (
                <MonthBar
                  key={l.goal.id}
                  goal={l.goal}
                  topic={topicOf(l.goal)}
                  left={l.continuesLeft}
                  right={l.continuesRight}
                  onOpen={onOpenGoal}
                  style={{
                    left: `calc(${(l.startCol / 7) * 100}% + 2px)`,
                    width: `calc(${((l.endCol - l.startCol + 1) / 7) * 100}% - 4px)`,
                    top: l.lane * LANE_PX,
                  }}
                />
              ))}
            </div>
          </div>
        )
      })}
    </div>
  )
}
