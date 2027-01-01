import { COLORS } from './chartTheme'

/** Average progress per group: a magnitude, so one hue; names carry identity. */
export function GroupBreakdown({
  groups,
}: {
  groups: { id: string; name: string; avg_progress: number | null }[]
}) {
  const rows = groups
    .filter((g): g is typeof g & { avg_progress: number } => g.avg_progress !== null)
    .sort((a, b) => b.avg_progress - a.avg_progress)
  if (rows.length === 0) return <p className="text-sm text-fg-muted">No active goals with progress yet.</p>
  return (
    <ul className="flex flex-col gap-3">
      {rows.map((g) => (
        <li key={g.id} className="grid grid-cols-[minmax(0,8rem)_1fr_3rem] items-center gap-3 text-sm">
          <span className="truncate">{g.name}</span>
          <span aria-hidden className="h-2 overflow-hidden rounded-full bg-surface-3">
            <span
              className="block h-full rounded-full"
              style={{ width: `${Math.round(g.avg_progress * 100)}%`, background: COLORS.green }}
            />
          </span>
          <span className="text-right text-fg-muted tabular">{Math.round(g.avg_progress * 100)}%</span>
        </li>
      ))}
    </ul>
  )
}
