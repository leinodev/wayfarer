import { Link } from 'react-router'

import { useInsights } from './api'
import { InsightCard } from './InsightCard'

const MAX_ON_GOAL_PAGE = 4

/** The goal page's slice of the analysis; renders nothing until there is something to say. */
export function GoalInsights({ goalId }: { goalId: string }) {
  const insights = useInsights({ goalId })
  const items = insights.data?.insights.slice(0, MAX_ON_GOAL_PAGE) ?? []
  if (items.length === 0) return null
  return (
    <section aria-labelledby="goal-insights" className="flex flex-col gap-3">
      <div className="flex items-baseline justify-between">
        <h2 id="goal-insights" className="text-sm font-medium text-fg-muted">
          Insights
        </h2>
        <Link to="/insights" className="text-xs text-green-400 hover:text-green-300">
          All insights
        </Link>
      </div>
      {items.map((insight) => (
        <InsightCard key={insight.id} insight={insight} showGoalLink={false} />
      ))}
    </section>
  )
}
