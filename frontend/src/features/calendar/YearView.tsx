import { eachDayOfInterval, format } from 'date-fns'

import { CalendarHeatmap } from '@/components/charts/CalendarHeatmap'
import { parseISODate, toISODate } from '@/lib/dates'

import { plural } from './calendarText'
import type { ViewProps } from './viewProps'

const MAX_TITLES = 3

export function YearView({ cal, date, onOpenDay, onOpenMonth, onOpenGoal }: ViewProps) {
  const year = parseISODate(date).getFullYear()
  const perDay = new Map<string, { goals: Set<string>; value: number }>()
  for (const a of cal.activity) {
    const d = perDay.get(a.date) ?? { goals: new Set(), value: 0 }
    d.goals.add(a.goal_id)
    d.value += a.value
    perDay.set(a.date, d)
  }
  const days = eachDayOfInterval({ start: new Date(year, 0, 1), end: new Date(year, 11, 31) }).map((d) => {
    const iso = toISODate(d)
    const hit = perDay.get(iso)
    return { date: iso, count: hit?.goals.size ?? 0, value: hit?.value ?? 0 }
  })
  const months = Array.from({ length: 12 }, (_, m) => {
    const prefix = `${year}-${String(m + 1).padStart(2, '0')}`
    return {
      start: `${prefix}-01`,
      name: format(new Date(year, m, 1), 'MMMM'),
      deadlines: cal.goals.filter((g) => g.deadline?.startsWith(prefix)).sort((a, b) => a.deadline!.localeCompare(b.deadline!)),
      completions: cal.goals.filter((g) => g.completed_on?.startsWith(prefix)).length,
    }
  })

  return (
    <div className="flex flex-col gap-4">
      <div className="rounded-[10px] border border-border bg-surface p-4">
        <CalendarHeatmap days={days} onSelect={onOpenDay} />
      </div>
      <ul className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        {months.map((m) => (
          <li key={m.start} className="flex flex-col gap-1.5 rounded-[10px] border border-border bg-surface p-3">
            <button
              type="button"
              aria-label={`${m.name}: ${m.deadlines.length ? plural(m.deadlines.length, 'deadline') : 'no deadlines'}${m.completions ? `, ${m.completions} completed` : ''}`}
              onClick={() => onOpenMonth(m.start)}
              className="flex items-baseline justify-between gap-2 text-left hover:text-green-300"
            >
              <span className="text-sm font-semibold">{m.name}</span>
              <span className="text-xs text-fg-muted tabular">
                {m.deadlines.length} due{m.completions ? ` · ${m.completions} done` : ''}
              </span>
            </button>
            <ul className="flex flex-col text-xs text-fg-muted">
              {m.deadlines.slice(0, MAX_TITLES).map((g) => (
                <li key={g.id}>
                  <button type="button" onClick={() => onOpenGoal(g)} className="w-full truncate text-left hover:text-fg">
                    {g.title}
                  </button>
                </li>
              ))}
              {m.deadlines.length > MAX_TITLES && <li className="text-fg-faint">+{m.deadlines.length - MAX_TITLES} more</li>}
            </ul>
          </li>
        ))}
      </ul>
    </div>
  )
}
