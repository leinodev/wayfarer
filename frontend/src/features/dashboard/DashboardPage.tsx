import { BarChart3 } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { BurnupChart } from '@/components/charts/BurnupChart'
import { CalendarHeatmap } from '@/components/charts/CalendarHeatmap'
import { ChartCard, ChartEmpty } from '@/components/charts/ChartCard'
import { CorrelationMatrix } from '@/components/charts/CorrelationMatrix'
import { GroupBreakdown } from '@/components/charts/GroupBreakdown'
import { HabitBars } from '@/components/charts/HabitBars'
import { KpiTile } from '@/components/charts/KpiTile'
import { TrendLines } from '@/components/charts/TrendLines'
import { WeekdayBars } from '@/components/charts/WeekdayBars'
import { EmptyState } from '@/components/ui/EmptyState'
import { controlClass, SelectField } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { SampleDataButton } from '@/features/demo/DemoBanner'
import { useGoals } from '@/features/goals/api'
import { useGroups } from '@/features/groups/api'
import type { WindowDays } from '@/features/insights/api'

import { useBurnup, useDashboard, type Dashboard } from './api'

const WINDOWS: WindowDays[] = [30, 90, 180, 365]
const pct = (v: number | null) => (v == null ? null : `${Math.round(v * 100)}%`)
const plural = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

export function DashboardPage() {
  const [params, setParams] = useSearchParams()
  const days = (Number(params.get('days')) || 90) as WindowDays
  const groupId = params.get('group') ?? undefined
  const dashboard = useDashboard({ days, groupId })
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
          <h1 className="text-2xl font-semibold tracking-tight">Dashboard</h1>
          <p className="mt-1 text-sm text-fg-muted">The shape of your last {days} days.</p>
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

      {dashboard.isPending ? (
        <Spinner />
      ) : dashboard.isError ? (
        <p role="alert" className="text-sm text-red-300">
          Couldn't load the dashboard. Please try again.
        </p>
      ) : isEmpty(dashboard.data) ? (
        <EmptyState
          icon={BarChart3}
          title="Nothing to chart yet"
          description="Charts fill in as you log progress and check in. Add a goal, or try sample data to see a full dashboard."
          action={
            <div className="flex flex-wrap items-center justify-center gap-3">
              <Link to="/goals" className="text-sm font-medium text-green-400 hover:text-green-300">
                Go to goals
              </Link>
              <SampleDataButton />
            </div>
          }
        />
      ) : (
        <DashboardBody data={dashboard.data} groups={(groups.data ?? []).filter((g) => !groupId || g.id === groupId)} />
      )}
    </section>
  )
}

function isEmpty(data: Dashboard): boolean {
  return data.summary.active_goals === 0 && data.summary.entries_logged === 0 && data.checkins.length === 0
}

function DashboardBody({
  data,
  groups,
}: {
  data: Dashboard
  groups: { id: string; name: string; avg_progress: number | null }[]
}) {
  const { summary } = data
  const hasRatings = data.checkins.some((c) => c.mood_avg != null || c.energy_avg != null || c.stress_avg != null || c.productivity_avg != null)
  const hasSleep = data.checkins.some((c) => c.sleep_hours_avg != null)
  return (
    <>
      <div className="flex flex-col gap-2">
        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <KpiTile label="Active goals" value={String(summary.active_goals)} hint={`${summary.goals_completed} completed`} />
          <KpiTile label="On track" value={pct(summary.on_track_pct)} hint="goals with deadlines" />
          <KpiTile label="Habit completion" value={pct(summary.habit_rate)} delta={summary.habit_rate_delta} deltaFormat="points" />
          <KpiTile label="Check-in streak" value={plural(summary.checkin_streak, 'day')} />
        </div>
        {summary.best_streak && (
          <p className="text-xs text-fg-muted">
            Best streak: {summary.best_streak.title}, {plural(summary.best_streak.length, summary.best_streak.unit)}
          </p>
        )}
      </div>

      <ChartCard title="Activity" info="Each square is a day; brighter means more goals moved.">
        <CalendarHeatmap days={data.activity} />
      </ChartCard>

      <div className="grid gap-4 lg:grid-cols-2">
        <BurnupCard />
        <ChartCard title="Habits by period" info="Green met the target, red missed it, gray is still running.">
          <HabitBars habits={data.habits} />
        </ChartCard>
        <ChartCard title="Habits by weekday" info="Share of days your habits got done.">
          {data.weekday ? <WeekdayBars values={data.weekday} /> : <ChartEmpty>Not enough habit history yet.</ChartEmpty>}
        </ChartCard>
        <ChartCard title="How things move together" info="Green: rise together. Red: one rises as the other falls. Associations, not causes.">
          <CorrelationMatrix labels={data.correlations.labels} matrix={data.correlations.matrix} n={data.correlations.n} />
        </ChartCard>
        <ChartCard title="Mood, energy, stress & productivity" info="7-day rolling averages of your check-ins (1–5).">
          {hasRatings ? (
            <TrendLines rows={data.checkins} metrics={['mood', 'energy', 'stress', 'productivity']} />
          ) : (
            <ChartEmpty>Check in for a few days to see trends.</ChartEmpty>
          )}
        </ChartCard>
        <ChartCard title="Sleep" info="7-day rolling average, hours.">
          {hasSleep ? (
            <TrendLines rows={data.checkins} metrics={['sleep_hours']} domain={['auto', 'auto']} />
          ) : (
            <ChartEmpty>Add sleep to your check-ins to see it here.</ChartEmpty>
          )}
        </ChartCard>
        <ChartCard title="Groups" info="Average progress of active goals.">
          <GroupBreakdown groups={groups} />
        </ChartCard>
      </div>
    </>
  )
}

function BurnupCard() {
  const goals = useGoals({ status: 'active' })
  const candidates = (goals.data ?? [])
    .filter((g) => g.kind !== 'habit')
    .sort((a, b) => (a.deadline ?? '9999').localeCompare(b.deadline ?? '9999'))
  const [picked, setPicked] = useState<string>()
  const goalId = picked ?? candidates[0]?.id
  const burnup = useBurnup(goalId)

  return (
    <ChartCard
      title="Progress vs pace"
      info="Filled: done so far. Dashed: the even pace to the deadline."
      action={
        candidates.length > 0 && (
          <label className="flex items-center gap-2 text-xs text-fg-muted">
            <span className="sr-only">Goal</span>
            <select aria-label="Goal" value={goalId} onChange={(e) => setPicked(e.target.value)} className={`${controlClass} h-8 max-w-48 text-xs`}>
              {candidates.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.title}
                </option>
              ))}
            </select>
          </label>
        )
      }
    >
      {candidates.length === 0 ? (
        <ChartEmpty>Add a target or milestone to see progress against pace.</ChartEmpty>
      ) : burnup.data ? (
        <BurnupChart points={burnup.data.points} target={burnup.data.target} unit={burnup.data.unit} deadline={burnup.data.deadline} />
      ) : (
        <Spinner />
      )}
    </ChartCard>
  )
}
