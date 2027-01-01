import { eachMonthOfInterval, format } from 'date-fns'
import { useEffect, useId, useRef, type ReactNode } from 'react'
import { Link } from 'react-router'

import { Badge } from '@/components/ui/Badge'
import { groupFill, groupSwatch } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'
import { parseISODate, toISODate } from '@/lib/dates'

import type { CalendarGoal, HabitPeriod } from './api'
import { daysBetween, type TimelineZoom } from './calendarDates'
import { crunchWeeks, spanEnd, timelineRows } from './calendarModel'
import { goalLabel, riskBadge } from './calendarText'
import { barStyle } from './barStyle'
import type { Topic, ViewProps } from './viewProps'

/** Pixels per day at each zoom. */
const DAY_PX: Record<TimelineZoom, number> = { month: 28, quarter: 10, year: 3.5 }
/** Width of the sticky title column (CSS custom property shared by header, rows and overlays). */
const LABEL_W = '[--label-w:8rem] sm:[--label-w:14rem]'

type Scale = { px: number; days: number; from: string; to: string; x: (iso: string) => number }

export function TimelineView({ cal, today, zoom, by, topics, onOpenGoal }: ViewProps) {
  const px = DAY_PX[zoom]
  const from = cal.range_from
  const to = cal.range_to
  const days = daysBetween(from, to) + 1
  const x = (iso: string) => Math.max(0, Math.min(days, daysBetween(from, iso))) * px
  const scale: Scale = { px, days, from, to, x }
  const width = days * px
  const names = new Map([...topics].map(([id, t]) => [id, t.name]))
  const sections = timelineRows(cal.goals, names, by)
  const months = eachMonthOfInterval({ start: parseISODate(from), end: parseISODate(to) }).map(toISODate)
  const crunch = [...crunchWeeks(cal.goals).keys()]
  const showToday = from <= today && today <= to
  const scroller = useRef<HTMLDivElement>(null)
  const todayX = x(today)

  // Bring today about a third of the way in, so the recent past and near future are both visible.
  useEffect(() => {
    const el = scroller.current
    if (el && showToday) el.scrollLeft = Math.max(0, todayX - el.clientWidth / 3)
  }, [todayX, showToday])

  return (
    <div ref={scroller} className={cn('overflow-x-auto rounded-[10px] border border-border', LABEL_W)}>
      <div className="relative min-w-full" style={{ width: `calc(var(--label-w) + ${width}px)` }}>
        <div aria-hidden className="flex border-b border-border bg-surface text-[11px] text-fg-faint">
          <div className="sticky left-0 z-10 w-(--label-w) shrink-0 bg-surface" />
          <div className="relative h-7" style={{ width }}>
            {months.map((m) => (
              <span key={m} className="absolute top-0 h-full border-l border-border pt-1.5 pl-1 whitespace-nowrap" style={{ left: x(m) }}>
                {format(parseISODate(m), zoom === 'year' ? 'MMM' : 'MMM yyyy')}
              </span>
            ))}
          </div>
        </div>
        {sections.map((s) => (
          <Section key={s.key} label={s.label} topic={by === 'topic' ? topics.get(s.key) : undefined}>
            {s.rows.map(({ goal, depth }) => (
              <Row
                key={goal.id}
                goal={goal}
                depth={depth}
                topic={topics.get(goal.group_id)}
                periods={goal.kind === 'habit' ? cal.habit_periods.filter((p) => p.goal_id === goal.id) : []}
                scale={scale}
                onOpen={onOpenGoal}
              />
            ))}
          </Section>
        ))}
        <div aria-hidden className="pointer-events-none absolute inset-y-0 right-0 left-(--label-w)">
          {crunch.map((monday) => (
            <div key={monday} className="absolute inset-y-0 bg-amber-400/8" style={{ left: x(monday), width: 7 * px }} />
          ))}
          {showToday && <div className="absolute inset-y-0 w-0.5 bg-green-400/80" style={{ left: todayX + px / 2 }} />}
        </div>
      </div>
    </div>
  )
}

function Section({ label, topic, children }: { label: string; topic: Topic | undefined; children: ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="border-b border-border last:border-b-0">
      <h3
        id={id}
        className="sticky left-0 flex w-max items-center gap-2 px-3 pt-3 pb-1 text-xs font-semibold tracking-wide text-fg-muted uppercase"
      >
        {topic && <span aria-hidden className={cn('size-2 rounded-full', groupSwatch[topic.color])} />}
        {label}
      </h3>
      <ul className="pb-2">{children}</ul>
    </section>
  )
}

function Row({
  goal,
  depth,
  topic,
  periods,
  scale: { px, days, from, to, x },
  onOpen,
}: {
  goal: CalendarGoal
  depth: number
  topic: Topic | undefined
  periods: HabitPeriod[]
  scale: Scale
  onOpen: (g: CalendarGoal) => void
}) {
  const clippedLeft = goal.span_start < from
  const clippedRight = spanEnd(goal) > to
  const left = x(goal.span_start)
  const edge = (iso: string) => Math.min(days, daysBetween(from, iso) + 1) * px
  const barEnd = edge(goal.span_end)
  const tailEnd = edge(spanEnd(goal))
  const badge = riskBadge(goal)
  const solid = topic ? groupFill[topic.color] : 'var(--color-slate)'

  return (
    <li data-depth={depth} className="flex h-9 items-center">
      <div
        className="sticky left-0 z-10 flex w-(--label-w) shrink-0 items-center self-stretch bg-bg pr-2"
        style={{ paddingLeft: `${0.75 + depth}rem` }}
      >
        <Link
          to={`/goals/${goal.id}`}
          className={cn('truncate text-sm hover:text-green-300', depth > 0 ? 'text-fg-muted' : 'text-fg')}
        >
          {goal.title}
        </Link>
      </div>
      <div className="relative h-full flex-1">
        <button
          type="button"
          aria-label={goalLabel(goal)}
          onClick={() => onOpen(goal)}
          className={cn(
            'absolute top-1/2 -translate-y-1/2 overflow-hidden rounded-md hover:brightness-125',
            goal.kind === 'habit' ? 'h-3' : 'h-5',
            clippedLeft ? 'rounded-l-none' : 'border-l-[3px]',
            goal.status === 'completed' && 'opacity-60',
          )}
          style={{
            ...barStyle(topic),
            left,
            width: Math.max(px, barEnd - left),
            ...(goal.open_ended ? { maskImage: 'linear-gradient(to right, black 70%, transparent)' } : {}),
          }}
        >
          {goal.kind !== 'habit' && (
            <span aria-hidden className="absolute inset-y-0 left-0" style={{ width: `${goal.progress * 100}%`, background: solid, opacity: 0.55 }} />
          )}
          {goal.kind !== 'habit' && goal.expected_progress != null && goal.expected_progress > 0 && (
            <span aria-hidden className="absolute inset-y-0 w-0.5 bg-fg/80" style={{ left: `${Math.min(1, goal.expected_progress) * 100}%` }} />
          )}
          {periods.map((p) => (
            <span
              key={p.start}
              aria-hidden
              className={cn('absolute inset-y-0.5 w-0.5 rounded-full', p.met ? 'bg-green-400' : 'bg-fg-faint')}
              style={{ left: Math.max(0, x(p.end) - left) }}
            />
          ))}
          {clippedLeft && (
            <span aria-hidden className="absolute left-0.5 text-[10px] leading-5 text-fg">
              ‹
            </span>
          )}
        </button>
        {goal.overdue_days > 0 && (
          <span
            aria-hidden
            className="absolute top-1/2 h-5 -translate-y-1/2 rounded-r-md border border-red-500/70 bg-[repeating-linear-gradient(135deg,var(--color-red-500)_0_2px,transparent_2px_6px)] opacity-70"
            style={{ left: barEnd, width: Math.max(0, tailEnd - barEnd) }}
          />
        )}
        {clippedRight && (
          <span aria-hidden className="absolute top-1/2 right-1 -translate-y-1/2 text-[10px]">
            ›
          </span>
        )}
        <span className="absolute top-1/2 flex -translate-y-1/2 items-center gap-1" style={{ left: tailEnd + 6 }}>
          {goal.open_ended && (
            <span aria-hidden className="text-xs text-fg-faint">
              ⇢
            </span>
          )}
          {badge && <Badge tone={badge.tone}>{badge.text}</Badge>}
        </span>
      </div>
    </li>
  )
}
