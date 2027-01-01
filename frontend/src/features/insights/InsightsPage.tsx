import { Lightbulb } from 'lucide-react'
import { useSearchParams } from 'react-router'

import { EmptyState } from '@/components/ui/EmptyState'
import { SelectField } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { DemoBanner, SampleDataButton } from '@/features/demo/DemoBanner'
import { useGroups } from '@/features/groups/api'

import { useInsights, type Insight, type WindowDays } from './api'
import { HistoryLimitNote } from './HistoryLimitNote'
import { InsightCard } from './InsightCard'
import { LockedInsights } from './LockedInsights'

const WINDOWS: WindowDays[] = [30, 90, 180, 365]

const SECTIONS: { title: string; description: string; match: (i: Insight) => boolean }[] = [
  {
    title: 'Needs attention',
    description: 'Deadlines at risk, broken habits and neglected goals.',
    match: (i) => i.severity >= 3,
  },
  { title: 'Wins', description: "What's working. Keep doing it.", match: (i) => i.severity === 2 },
  { title: 'Patterns', description: 'Rhythms and links in your data.', match: (i) => i.severity <= 1 },
]

export function InsightsPage() {
  const [params, setParams] = useSearchParams()
  const days = (Number(params.get('days')) || 90) as WindowDays
  const groupId = params.get('group') ?? undefined
  const insights = useInsights({ days, groupId })
  const groups = useGroups()

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Insights</h1>
          <p className="mt-1 text-sm text-fg-muted">What your logging says about your habits and days.</p>
        </div>
        <div className="flex gap-3">
          <SelectField label="Window" value={String(days)} onChange={(e) => setParam('days', e.target.value)}>
            {WINDOWS.map((w) => (
              <option key={w} value={w}>
                Last {w} days
              </option>
            ))}
          </SelectField>
          <SelectField label="Group" value={groupId ?? ''} onChange={(e) => setParam('group', e.target.value)}>
            <option value="">All groups</option>
            {(groups.data ?? []).map((g) => (
              <option key={g.id} value={g.id}>
                {g.name}
              </option>
            ))}
          </SelectField>
        </div>
      </header>
      <DemoBanner />

      {insights.data?.history_limit_days && <HistoryLimitNote days={insights.data.history_limit_days} />}
      {insights.isPending ? (
        <Spinner label="Analyzing…" />
      ) : insights.isError ? (
        <p role="alert" className="text-sm text-red-300">
          Couldn't analyze your data right now. Please try again.
        </p>
      ) : insights.data.insights.length === 0 ? (
        <>
          <EmptyState
            icon={Lightbulb}
            title="Insights unlock as you log"
            description={`Most insights need about two weeks of logging and check-ins. You have ${insights.data.logged_days} logged days and ${insights.data.checkin_days} check-ins so far.`}
            action={<SampleDataButton />}
          />
          <LockedInsights items={insights.data.locked ?? []} />
        </>
      ) : (
        <>
          {SECTIONS.map((section) => {
            const items = insights.data.insights.filter(section.match)
            if (items.length === 0) return null
            const headingId = `insights-${section.title.replace(/\s+/g, '-').toLowerCase()}`
            return (
              <section key={section.title} aria-labelledby={headingId} className="flex flex-col gap-3">
                <div>
                  <h2 id={headingId} className="text-lg font-semibold">
                    {section.title}
                  </h2>
                  <p className="text-sm text-fg-muted">{section.description}</p>
                </div>
                <div className="grid gap-3 lg:grid-cols-2">
                  {items.map((insight) => (
                    <InsightCard key={insight.id} insight={insight} />
                  ))}
                </div>
              </section>
            )
          })}
          <LockedInsights items={insights.data.locked ?? []} />
          <p className="border-t border-border pt-4 text-xs text-fg-faint">
            Associations, not causes. Based on {insights.data.logged_days} days with logged progress and{' '}
            {insights.data.checkin_days} check-ins over the last {insights.data.window_days} days.
            Findings are only shown when they survive a correction for testing many patterns at once.
          </p>
        </>
      )}
    </section>
  )
}
