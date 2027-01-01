import { CheckCircle2, FileText } from 'lucide-react'
import { useId, useState, type ReactNode } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { QuickLogDialog } from '@/features/progress/QuickLogDialog'
import { formatNumber } from '@/lib/format'

import type { CalendarGoal } from './api'
import { eventsByDay, periodOn, riskOf, spansOn } from './calendarModel'
import { ExtraRow } from './extras'
import { GoalRow } from './GoalRow'
import type { ViewProps } from './viewProps'

const RISK_ORDER = { overdue: 0, behind: 1, on_track: 2, done: 3 } as const
const PERIOD_WORD = { daily: 'today', weekly: 'this week', monthly: 'this month' } as const

export function DaySection({ title, count, children }: { title: string; count?: number; children: ReactNode }) {
  const id = useId()
  return (
    <Card className="p-3 sm:p-4">
      <section aria-labelledby={id} className="flex flex-col gap-1">
        <div className="flex items-center gap-2 px-3">
          <h3 id={id} className="text-sm font-semibold">
            {title}
          </h3>
          {count !== undefined && <span className="text-xs text-fg-faint tabular">{count}</span>}
        </div>
        {children}
      </section>
    </Card>
  )
}

export function DayView({ cal, date, today, topics, onOpenGoal, extras = [] }: ViewProps) {
  const [logging, setLogging] = useState<string | null>(null)
  const isToday = date === today
  const ev = eventsByDay(cal).get(date)
  const topicOf = (g: CalendarGoal) => topics.get(g.group_id)
  const row = (g: CalendarGoal, progress = true) => (
    <GoalRow key={g.id} goal={g} topic={topicOf(g)} onOpen={onOpenGoal} progress={progress} />
  )

  const overdue = isToday ? cal.goals.filter((g) => g.status === 'active' && g.overdue_days > 0) : []
  const due = cal.goals.filter((g) => g.deadline === date && !overdue.includes(g))
  const habits = cal.goals
    .filter((g) => g.kind === 'habit')
    .map((g) => ({ goal: g, period: periodOn(cal, g.id, date) }))
    .filter((h) => h.period)
  const shown = new Set([...overdue, ...due].map((g) => g.id))
  const inProgress = spansOn(cal, date)
    .filter((g) => g.kind !== 'habit' && g.status !== 'completed' && !shown.has(g.id))
    .sort((a, b) => RISK_ORDER[riskOf(a) ?? 'done'] - RISK_ORDER[riskOf(b) ?? 'done'] || a.priority - b.priority)
  const logged = ev?.activity ?? []
  const started = ev?.starts ?? []
  const completed = ev?.completions ?? []
  const checkedIn = cal.checkin_dates.includes(date)
  const notes = cal.artefacts_created.filter((n) => n.date === date)
  const goalTitle = new Map(cal.goals.map((g) => [g.id, g.title]))

  const sections = [
    overdue.length > 0 && (
      <DaySection key="overdue" title="Overdue" count={overdue.length}>
        <ul>{overdue.map((g) => row(g))}</ul>
      </DaySection>
    ),
    due.length > 0 && (
      <DaySection key="due" title="Due" count={due.length}>
        <ul>{due.map((g) => row(g))}</ul>
      </DaySection>
    ),
    habits.length > 0 && (
      <DaySection key="habits" title="Habits this period" count={habits.length}>
        <ul>
          {habits.map(({ goal, period }) => (
            <li key={goal.id} className="flex items-center gap-3 rounded-lg px-3 py-2">
              <button type="button" onClick={() => onOpenGoal(goal)} className="truncate text-sm font-medium hover:text-green-300">
                {goal.title}
              </button>
              <span className="text-sm tabular">{`${period!.done} / ${period!.target}`}</span>
              <span className="text-xs text-fg-muted">{PERIOD_WORD[goal.cadence ?? 'weekly']}</span>
              {period!.met && <CheckCircle2 aria-label="Target met" className="size-4 text-green-400" />}
              {isToday && goal.status === 'active' && (
                <Button size="sm" variant="secondary" className="ml-auto" aria-label={`Log ${goal.title}`} onClick={() => setLogging(goal.id)}>
                  Log
                </Button>
              )}
            </li>
          ))}
        </ul>
      </DaySection>
    ),
    inProgress.length > 0 && (
      <DaySection key="progress" title="In progress" count={inProgress.length}>
        <ul>{inProgress.map((g) => row(g))}</ul>
      </DaySection>
    ),
    logged.length > 0 && (
      <DaySection key="logged" title="Logged" count={logged.length}>
        <ul className="flex flex-col gap-1 px-3 py-1 text-sm">
          {logged.map(({ goal, value }) => (
            <li key={goal.id}>
              +{formatNumber(value)}
              {goal.unit ? ` ${goal.unit}` : ''} · {goal.title}
            </li>
          ))}
        </ul>
      </DaySection>
    ),
    started.length > 0 && (
      <DaySection key="started" title="Started" count={started.length}>
        <ul>{started.map((g) => row(g, false))}</ul>
      </DaySection>
    ),
    completed.length > 0 && (
      <DaySection key="completed" title="Completed" count={completed.length}>
        <ul>{completed.map((g) => row(g, false))}</ul>
      </DaySection>
    ),
    notes.length > 0 && (
      <DaySection key="notes" title="Notes written" count={notes.length}>
        <ul className="flex flex-col">
          {notes.map((n) => (
            <li key={n.artefact_id} className="flex items-center gap-2 rounded-lg px-3 py-2 text-sm">
              <FileText aria-hidden className="size-4 shrink-0 text-fg-muted" />
              <Link to={`/artefacts/${n.artefact_id}`} className="truncate font-medium hover:text-green-300">
                {n.title}
              </Link>
              {n.goal_id && goalTitle.has(n.goal_id) && (
                <span className="truncate text-xs text-fg-muted">{goalTitle.get(n.goal_id)}</span>
              )}
            </li>
          ))}
        </ul>
      </DaySection>
    ),
    ...extras.map((layer) => {
      const items = layer.extras.filter((e) => e.date === date)
      return (
        items.length > 0 && (
          <DaySection key={`layer-${layer.id}`} title={layer.label} count={items.length}>
            <ul>
              {items.map((e) => (
                <ExtraRow key={e.id} extra={e} />
              ))}
            </ul>
          </DaySection>
        )
      )
    }),
    (checkedIn || isToday) && (
      <DaySection key="checkin" title="Check-in">
        <p className="px-3 text-sm text-fg-muted">
          {checkedIn ? (
            'Checked in ✓'
          ) : (
            <Link to="/checkin" className="font-medium text-green-400 hover:text-green-300">
              Do today's check-in
            </Link>
          )}
        </p>
      </DaySection>
    ),
  ].filter(Boolean)

  return (
    <div className="flex flex-col gap-3">
      {sections.length > 0 ? (
        sections
      ) : (
        <p className="rounded-[10px] border border-dashed border-border px-6 py-10 text-center text-sm text-fg-muted">
          Nothing scheduled. A good day to get ahead.
        </p>
      )}
      <QuickLogDialog open={logging !== null} onClose={() => setLogging(null)} defaultGoalId={logging ?? undefined} />
    </div>
  )
}
