import { cn } from '@/lib/cn'

/** A headline number. Change is shown with an arrow, a sign and words, never colour alone. */
export function KpiTile({
  label,
  value,
  hint,
  delta,
  deltaFormat = 'number',
}: {
  label: string
  value: string | null
  hint?: string
  delta?: number | null
  deltaFormat?: 'points' | 'number'
}) {
  const amount =
    delta == null ? null : deltaFormat === 'points' ? Math.round(Math.abs(delta) * 100) : Math.abs(delta)
  const unit = deltaFormat === 'points' ? (amount === 1 ? 'point' : 'points') : ''
  return (
    <div role="group" aria-label={label} className="flex flex-col gap-1 rounded-[10px] border border-border bg-surface p-4">
      <span className="text-xs text-fg-muted">{label}</span>
      <span className="text-2xl font-semibold tabular">{value ?? '—'}</span>
      <span className="flex items-center gap-2 text-xs">
        {delta != null && amount !== null && amount > 0 && (
          <>
            <span aria-hidden className={cn('tabular', delta > 0 ? 'text-green-400' : 'text-red-400')}>
              {delta > 0 ? '▲' : '▼'} {amount}
              {deltaFormat === 'points' ? ' pts' : ''}
            </span>
            <span className="sr-only">
              {delta > 0 ? 'up' : 'down'} {amount} {unit} vs the previous period
            </span>
          </>
        )}
        {hint && <span className="text-fg-faint">{hint}</span>}
      </span>
    </div>
  )
}
