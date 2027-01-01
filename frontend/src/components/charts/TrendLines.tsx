import { CartesianGrid, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'

import {
  axisProps,
  COLORS,
  dash,
  METRIC_LABEL,
  SERIES,
  shortDate,
  tooltipProps,
  type Metric,
} from './chartTheme'
import { DataTable } from './DataTable'

type Row = { date: string } & Partial<Record<`${Metric}_avg`, number | null>>

/** 7-day rolling averages. One axis only: ratings (1–5) and sleep (hours) are separate charts. */
export function TrendLines({
  rows,
  metrics,
  domain = [1, 5],
}: {
  rows: Row[]
  metrics: Metric[]
  domain?: [number, number] | ['auto', 'auto']
}) {
  const data = rows.map((r) => ({ ...r, label: shortDate(r.date) }))
  return (
    <div className="flex flex-col gap-2">
      {metrics.length > 1 && (
        <ul className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-fg-muted">
          {metrics.map((m) => (
            <li key={m} className="flex items-center gap-1.5">
              <span aria-hidden className="h-0.5 w-4 rounded-full" style={{ background: SERIES[m] }} />
              {METRIC_LABEL[m]}
            </li>
          ))}
        </ul>
      )}
      <div className="h-48">
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -20 }}>
            <CartesianGrid stroke={COLORS.grid} vertical={false} />
            <XAxis dataKey="label" {...axisProps} minTickGap={28} />
            <YAxis {...axisProps} domain={domain} allowDecimals={false} />
            <Tooltip {...tooltipProps} formatter={(v: unknown, name: unknown) => [dash(v as number), METRIC_LABEL[String(name).replace('_avg', '') as Metric]]} />
            {metrics.map((m) => (
              <Line key={m} dataKey={`${m}_avg`} stroke={SERIES[m]} strokeWidth={2} dot={false} connectNulls isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </div>
      <DataTable
        caption={`${metrics.map((m) => METRIC_LABEL[m]).join(', ')}: 7-day average`}
        columns={['Date', ...metrics.map((m) => `${METRIC_LABEL[m]} (7-day avg)`)]}
        rows={rows.map((r) => [shortDate(r.date), ...metrics.map((m) => dash(r[`${m}_avg`]))])}
      />
    </div>
  )
}
