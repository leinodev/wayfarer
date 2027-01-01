import { BurnupChart } from '@/components/charts/BurnupChart'
import { ChartCard, ChartEmpty } from '@/components/charts/ChartCard'
import { useBurnup } from '@/features/dashboard/api'

/** Cumulative progress vs. the straight-line pace, for targets and milestones. */
export function GoalBurnup({ goalId }: { goalId: string }) {
  const burnup = useBurnup(goalId)
  return (
    <ChartCard title="Progress vs pace" info="Filled: what you've done. Dashed: the even pace to your deadline.">
      {burnup.data && burnup.data.points.length > 0 ? (
        <BurnupChart
          points={burnup.data.points}
          target={burnup.data.target}
          unit={burnup.data.unit}
          deadline={burnup.data.deadline}
          height={180}
        />
      ) : (
        <ChartEmpty>{burnup.isPending ? 'Loading…' : 'Log some progress to see the chart.'}</ChartEmpty>
      )}
    </ChartCard>
  )
}
