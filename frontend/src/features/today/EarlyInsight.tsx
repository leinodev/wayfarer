import { Lightbulb } from 'lucide-react'
import { useId } from 'react'
import { Link } from 'react-router'

import { useInsights } from '@/features/insights/api'

/** The most important finding so far, on Today, so insights are seen from the first week. */
export function EarlyInsight() {
  const insights = useInsights({})
  const id = useId()
  const top = insights.data?.insights[0]
  if (!top) return null
  return (
    <section aria-labelledby={id} className="flex items-start gap-3 rounded-lg border border-border bg-surface p-4">
      <Lightbulb aria-hidden className="mt-0.5 size-4 shrink-0 text-amber-400" />
      <div className="flex min-w-0 flex-1 flex-col gap-1">
        <h2 id={id} className="text-xs font-medium uppercase tracking-wide text-fg-muted">
          Early insight
        </h2>
        <p className="font-medium">{top.title}</p>
        <p className="text-sm text-fg-muted">{top.detail}</p>
      </div>
      <Link to="/insights" className="shrink-0 text-sm font-medium text-green-400 hover:text-green-300">
        All insights
      </Link>
    </section>
  )
}
