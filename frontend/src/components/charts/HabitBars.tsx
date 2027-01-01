import { Bar, BarChart, Cell, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import type { Schemas } from '@/api/client'

import { axisProps, COLORS, shortDate, tooltipProps } from './chartTheme'
import { DataTable } from './DataTable'

type Habit = Schemas['HabitPeriods']

const status = (p: Habit['periods'][number]) => (p.met ? 'met' : p.partial ? 'in progress' : 'missed')

/** Small multiples: one bar chart per habit; green bars met the target, red missed it. */
export function HabitBars({ habits }: { habits: Habit[] }) {
  if (habits.length === 0) return <p className="text-sm text-fg-muted">No habits in this view yet.</p>
  return (
    <div className="grid gap-5 sm:grid-cols-2">
      {habits.map((habit) => {
        const data = habit.periods.map((p) => ({ ...p, label: shortDate(p.start) }))
        return (
          <div key={habit.goal_id} className="flex flex-col gap-1">
            <h4 className="truncate text-xs font-medium text-fg-muted">{habit.title}</h4>
            <div className="h-24">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={data} margin={{ top: 4, right: 4, bottom: 0, left: -28 }} barCategoryGap={2}>
                  <XAxis dataKey="label" {...axisProps} hide />
                  <YAxis {...axisProps} allowDecimals={false} width={36} />
                  <Tooltip {...tooltipProps} cursor={{ fill: '#17201c' }} formatter={(v: unknown) => [`${v} of ${habit.target}`, 'Done']} />
                  <ReferenceLine y={habit.target} stroke={COLORS.faint} strokeDasharray="3 3" />
                  <Bar dataKey="done" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                    {data.map((p) => (
                      <Cell key={p.start} fill={p.met ? COLORS.green : p.partial ? COLORS.faint : COLORS.redSoft} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
            <DataTable
              caption={`${habit.title} periods`}
              columns={['Period starting', 'Done', 'Status']}
              rows={habit.periods.map((p) => [shortDate(p.start), `${p.done} of ${habit.target}`, status(p)])}
            />
          </div>
        )
      })}
    </div>
  )
}
