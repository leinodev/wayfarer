import {
  Area,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'

import { axisProps, COLORS, dash, shortDate, tooltipProps } from './chartTheme'
import { DataTable } from './DataTable'

type Point = { date: string; actual: number | null; ideal: number | null }

/** Cumulative progress (filled) against the straight-line pace to the deadline (dashed). */
export function BurnupChart({
  points,
  target,
  unit,
  deadline,
  height = 220,
}: {
  points: Point[]
  target: number
  unit: string | null
  deadline: string | null
  height?: number
}) {
  const data = points.map((p) => ({ ...p, label: shortDate(p.date) }))
  const top = Math.max(target, ...points.map((p) => p.actual ?? 0))
  const units = unit ?? ''
  return (
    <div>
      <div style={{ height }}>
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={data} margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
            <CartesianGrid stroke={COLORS.grid} vertical={false} />
            <XAxis dataKey="label" {...axisProps} minTickGap={24} />
            <YAxis {...axisProps} domain={[0, Math.ceil(top)]} allowDecimals={false} />
            <Tooltip {...tooltipProps} formatter={(v: unknown, name: unknown) => [`${dash(v as number)} ${units}`.trim(), name === 'actual' ? 'Done' : 'On pace']} />
            <ReferenceLine y={target} stroke={COLORS.faint} strokeDasharray="2 4" />
            {deadline && <ReferenceLine x={shortDate(deadline)} stroke={COLORS.red} label={{ value: 'Deadline', fill: COLORS.redSoft, fontSize: 10, position: 'insideTopRight' }} />}
            <Line dataKey="ideal" name="ideal" stroke={COLORS.faint} strokeDasharray="5 5" strokeWidth={2} dot={false} connectNulls isAnimationActive={false} />
            <Area dataKey="actual" name="actual" stroke={COLORS.greenSoft} fill={COLORS.green} fillOpacity={0.15} strokeWidth={2} dot={false} connectNulls={false} isAnimationActive={false} />
          </ComposedChart>
        </ResponsiveContainer>
      </div>
      <DataTable
        caption={`Progress over time${unit ? ` (${unit})` : ''}`}
        columns={['Date', 'Done', 'On pace']}
        rows={points.map((p) => [shortDate(p.date), dash(p.actual), dash(p.ideal)])}
      />
    </div>
  )
}
