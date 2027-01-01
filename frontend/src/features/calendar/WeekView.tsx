import { format } from 'date-fns'
import { CheckCircle2, Flag, Play } from 'lucide-react'
import type { ReactNode } from 'react'

import { groupSwatch } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'
import { parseISODate } from '@/lib/dates'

import type { CalendarGoal } from './api'
import { addDaysISO, mondayOf } from './calendarDates'
import { eventsByDay, periodOn, spansOn } from './calendarModel'
import { plural } from './calendarText'
import { ExtraChip } from './extras'
import { extrasOn } from './extrasModel'
import type { ViewProps } from './viewProps'

export function WeekView({ cal, date, today, topics, onOpenGoal, onOpenDay, extras = [] }: ViewProps) {
  const monday = mondayOf(date)
  const week = Array.from({ length: 7 }, (_, i) => addDaysISO(monday, i))
  const events = eventsByDay(cal)
  const habits = cal.goals
    .filter((g) => g.kind === 'habit')
    .map((g) => ({ goal: g, period: periodOn(cal, g.id, monday) ?? periodOn(cal, g.id, week[6]) }))
    .filter((h) => h.period)
  const dot = (g: CalendarGoal) => {
    const t = topics.get(g.group_id)
    return <span aria-hidden className={cn('size-1.5 shrink-0 rounded-full', t ? groupSwatch[t.color] : 'bg-slate')} />
  }
  const item = (prefix: string, icon: ReactNode, g: CalendarGoal, tone: string) => (
    <li key={`${prefix}-${g.id}`}>
      <button
        type="button"
        aria-label={`${prefix}: ${g.title}`}
        onClick={() => onOpenGoal(g)}
        className={cn('flex w-full items-center gap-1.5 rounded px-1.5 py-1 text-left text-xs hover:bg-surface-2', tone)}
      >
        {icon}
        {dot(g)}
        <span className="truncate">{g.title}</span>
      </button>
    </li>
  )

  return (
    <div className="flex flex-col gap-3">
      {habits.length > 0 && (
        <div className="flex flex-wrap gap-2 rounded-[10px] border border-border bg-surface p-3 text-xs">
          <span className="font-semibold text-fg-muted">Habits this week</span>
          {habits.map(({ goal, period }) => (
            <button
              key={goal.id}
              type="button"
              onClick={() => onOpenGoal(goal)}
              className={cn('flex items-center gap-1.5 rounded-full border px-2 py-0.5', period!.met ? 'border-green-500/60 text-green-300' : 'border-border text-fg-muted')}
            >
              {dot(goal)}
              {goal.title} {period!.done}/{period!.target}
            </button>
          ))}
        </div>
      )}
      <div className="grid gap-2 lg:grid-cols-7">
        {week.map((day) => {
          const ev = events.get(day)
          const label = format(parseISODate(day), 'EEEE, MMM d')
          const active = spansOn(cal, day).filter((g) => g.kind !== 'habit' && g.status === 'active').length
          const logged = new Set(ev?.activity.map((a) => a.goal.id)).size
          return (
            <section
              key={day}
              aria-label={label}
              className={cn('flex min-h-28 flex-col gap-1 rounded-[10px] border bg-surface p-2', day === today ? 'border-green-500/60' : 'border-border')}
            >
              <button
                type="button"
                aria-label={`Open ${label}`}
                aria-current={day === today ? 'date' : undefined}
                onClick={() => onOpenDay(day)}
                className="flex items-baseline gap-1.5 rounded px-1.5 py-1 text-left hover:bg-surface-2"
              >
                <span className="text-xs text-fg-muted">{format(parseISODate(day), 'EEE')}</span>
                <span className={cn('text-sm font-semibold', day === today && 'text-green-400')}>{parseISODate(day).getDate()}</span>
              </button>
              <ul className="flex flex-col">
                {ev?.deadlines.map((g) =>
                  item('Deadline', <Flag aria-hidden className="size-3 shrink-0" />, g, g.overdue_days > 0 ? 'text-red-300' : 'text-fg'),
                )}
                {ev?.completions.map((g) => item('Completed', <CheckCircle2 aria-hidden className="size-3 shrink-0" />, g, 'text-green-300'))}
                {ev?.starts.map((g) => item('Starts', <Play aria-hidden className="size-3 shrink-0" />, g, 'text-fg-muted'))}
                {extrasOn(extras, day).map(({ extra }) => (
                  <li key={`x-${extra.id}`} className="flex px-1.5 py-1 text-xs">
                    <ExtraChip extra={extra} />
                  </li>
                ))}
              </ul>
              <p className="mt-auto px-1.5 text-[11px] text-fg-faint">
                {[active > 0 && `${active} in progress`, logged > 0 && `${plural(logged, 'goal')} logged`, cal.checkin_dates.includes(day) && 'checked in']
                  .filter(Boolean)
                  .join(' · ')}
              </p>
            </section>
          )
        })}
      </div>
    </div>
  )
}
