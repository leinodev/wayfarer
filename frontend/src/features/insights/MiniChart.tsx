import { cn } from '@/lib/cn'

type Chart = { type?: string; labels?: string[]; values?: number[]; target?: number }

const W = 160
const H = 40

/** Tiny decorative-but-labelled chart inside an insight card. */
export function MiniChart({ chart }: { chart: Chart }) {
  const values = (chart.values ?? []).map(Number)
  const labels = chart.labels ?? []
  if (values.length === 0) return null
  const max = Math.max(...values, chart.target ?? 0, 1e-9)

  if (chart.type === 'line') {
    const points = values
      .map((v, i) => `${(i / Math.max(values.length - 1, 1)) * W},${H - (v / max) * (H - 4) - 2}`)
      .join(' ')
    return (
      <svg role="img" aria-label={`Weekly values: ${values.join(', ')}`} viewBox={`0 0 ${W} ${H}`} className="h-10 w-40">
        <polyline points={points} fill="none" strokeWidth={2} className="stroke-green-400" />
      </svg>
    )
  }

  const weekday = chart.type === 'weekday'
  const gap = 3
  const barW = (W - gap * (values.length - 1)) / values.length
  const lowest = Math.min(...values)
  const label = weekday
    ? `By weekday: ${values.map((v, i) => `${labels[i] ?? i} ${v}`).join(', ')}`
    : `Last ${values.length} periods: ${values.join(', ')}`
  return (
    <svg role="img" aria-label={label} viewBox={`0 0 ${W} ${H + (weekday ? 10 : 0)}`} className="h-12 w-40">
      {values.map((v, i) => {
        const h = Math.max((v / max) * H, 1.5)
        const met = chart.target != null ? v >= chart.target : !(weekday && v === lowest)
        return (
          <g key={i}>
            <rect
              x={i * (barW + gap)}
              y={H - h}
              width={barW}
              height={h}
              rx={1.5}
              className={cn(met ? 'fill-green-500' : 'fill-red-400/80')}
            />
            {weekday && (
              <text x={i * (barW + gap) + barW / 2} y={H + 9} textAnchor="middle" className="fill-fg-faint text-[7px]">
                {(labels[i] ?? '').slice(0, 1)}
              </text>
            )}
          </g>
        )
      })}
      {chart.target != null && (
        <line x1={0} x2={W} y1={H - (chart.target / max) * H} y2={H - (chart.target / max) * H} strokeDasharray="3 3" className="stroke-fg-faint" />
      )}
    </svg>
  )
}
