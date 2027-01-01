import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import { axisProps, COLORS, tooltipProps } from './chartTheme'
import { DataTable } from './DataTable'

const DAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
const pct = (v: number | null) => (v == null ? '—' : `${Math.round(v * 100)}%`)

/** Share of days each weekday your habits got done. */
export function WeekdayBars({ values }: { values: (number | null)[] }) {
  const data = DAYS.map((day, i) => ({ day, rate: values[i] ?? null }))
  return (
    <div>
      <div className="h-44">
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} margin={{ top: 8, right: 4, bottom: 0, left: -20 }}>
            <CartesianGrid stroke={COLORS.grid} vertical={false} />
            <XAxis dataKey="day" {...axisProps} />
            <YAxis {...axisProps} domain={[0, 1]} tickFormatter={(v: number) => `${Math.round(v * 100)}%`} />
            <Tooltip {...tooltipProps} cursor={{ fill: '#17201c' }} formatter={(v: unknown) => [pct(v as number), 'Done']} />
            <Bar dataKey="rate" fill={COLORS.green} radius={[4, 4, 0, 0]} isAnimationActive={false} />
          </BarChart>
        </ResponsiveContainer>
      </div>
      <DataTable caption="Habit completion by weekday" columns={['Weekday', 'Done']} rows={data.map((d) => [d.day, pct(d.rate)])} />
    </div>
  )
}
