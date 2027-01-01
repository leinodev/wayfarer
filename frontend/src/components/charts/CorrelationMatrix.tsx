import { cn } from '@/lib/cn'

import { divergingColor } from './chartTheme'

/** Fewer overlapping days than this and a coefficient means nothing. */
const MIN_DAYS = 14
const SHOW_VALUE_FROM = 0.3

export function CorrelationMatrix({
  labels,
  matrix,
  n,
}: {
  labels: string[]
  matrix: (number | null)[][]
  n: number[][]
}) {
  if (labels.length === 0) {
    return <p className="text-sm text-fg-muted">Log a few habits and check-ins to see how things move together.</p>
  }
  return (
    <div className="flex flex-col gap-3">
      <div className="overflow-x-auto">
        <table className="border-separate border-spacing-0.5 text-xs">
          <caption className="sr-only">How things move together (Spearman ρ, −1 to 1)</caption>
          <thead>
            <tr>
              <td />
              {labels.map((l) => (
                <th key={l} scope="col" className="max-w-16 truncate px-1 pb-1 text-left font-normal text-fg-muted" title={l}>
                  {l}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {labels.map((row, i) => (
              <tr key={row}>
                <th scope="row" className="max-w-28 truncate pr-2 text-right font-normal text-fg-muted" title={row}>
                  {row}
                </th>
                {labels.map((col, j) => {
                  const value = matrix[i]?.[j] ?? null
                  const days = n[i]?.[j] ?? 0
                  const usable = value !== null && days >= MIN_DAYS
                  const label = usable
                    ? `${row} × ${col}: ρ ${value.toFixed(2)}, ${days} days`
                    : `${row} × ${col}: not enough data`
                  return (
                    <td
                      key={col}
                      aria-label={label}
                      title={label}
                      className={cn(
                        'size-10 rounded-[3px] text-center tabular text-fg',
                        !usable && 'bg-[repeating-linear-gradient(45deg,#17201c_0,#17201c_3px,#1f2a25_3px,#1f2a25_6px)]',
                      )}
                      style={usable ? { background: divergingColor(value) } : undefined}
                    >
                      {usable && i !== j && Math.abs(value) >= SHOW_VALUE_FROM ? value.toFixed(2) : ''}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="flex items-center gap-2 text-[11px] text-fg-faint" aria-hidden>
        <span>−1 opposite</span>
        <span className="h-2 w-24 rounded-full" style={{ background: `linear-gradient(90deg, ${divergingColor(-1)}, ${divergingColor(0)}, ${divergingColor(1)})` }} />
        <span>+1 together</span>
        <span className="ml-2">Hatched: under {MIN_DAYS} shared days</span>
      </div>
    </div>
  )
}
