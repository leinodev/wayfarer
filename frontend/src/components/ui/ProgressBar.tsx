import { cn } from '@/lib/cn'

/** How far below the expected pace (in percentage points) counts as "behind". */
const BEHIND_MARGIN = 10

const clampPct = (x: number) => Math.round(Math.max(0, Math.min(1, x)) * 100)

export function ProgressBar({
  value,
  expected,
  label,
  size = 'md',
  decorative = false,
  className,
}: {
  value: number
  expected?: number | null
  label: string
  size?: 'sm' | 'md'
  /** Hide from assistive tech when the surrounding control already states the progress. */
  decorative?: boolean
  className?: string
}) {
  const pct = clampPct(value)
  // No pace to show until some progress is actually expected.
  const exp = expected == null || clampPct(expected) === 0 ? null : clampPct(expected)
  const behind = exp !== null && pct < exp - BEHIND_MARGIN
  return (
    <div
      {...(decorative
        ? { 'aria-hidden': true }
        : {
            role: 'progressbar',
            'aria-label': label,
            'aria-valuemin': 0,
            'aria-valuemax': 100,
            'aria-valuenow': pct,
            'aria-valuetext': exp !== null ? `${pct}% · expected ${exp}% by now` : undefined,
          })}
      data-tone={behind ? 'behind' : 'on-track'}
      className={cn(
        'relative w-full overflow-hidden rounded-full bg-surface-3',
        size === 'sm' ? 'h-1.5' : 'h-2.5',
        className,
      )}
    >
      <div
        className={cn(
          'h-full rounded-full transition-[width] duration-500 motion-reduce:transition-none',
          behind ? 'bg-red-400' : 'bg-green-500',
        )}
        style={{ width: `${pct}%` }}
      />
      {exp !== null && (
        <div
          aria-hidden
          title={`Expected ${exp}% by now`}
          className="absolute inset-y-0 w-0.5 bg-fg/80"
          style={{ left: `calc(${exp}% - 1px)` }}
        />
      )}
    </div>
  )
}
