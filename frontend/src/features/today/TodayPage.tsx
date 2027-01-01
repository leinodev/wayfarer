import { format } from 'date-fns'
import { CheckCircle2, SlidersHorizontal, Sparkles } from 'lucide-react'
import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Dialog } from '@/components/ui/Dialog'
import { EmptyState } from '@/components/ui/EmptyState'
import { SelectField } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { useToday } from '@/features/auth/api'
import type { Checkin } from '@/features/checkins/api'
import { CheckinForm } from '@/features/checkins/CheckinForm'
import { useGroups } from '@/features/groups/api'
import { QuickLogDialog } from '@/features/progress/QuickLogDialog'
import { parseISODate } from '@/lib/dates'
import { useIsMobile } from '@/lib/useMediaQuery'
import { ModuleSlots } from '@/modules/ModuleSlots'

import { useTodayList, type SortMode, type TodayData } from './api'
import { TrialBanner } from '@/features/billing/TrialBanner'
import { DemoBanner, SampleDataButton } from '@/features/demo/DemoBanner'

import { EarlyInsight } from './EarlyInsight'
import { InstallPrompt } from './InstallPrompt'
import { TodayItemRow } from './TodayItemRow'

const SORTS: { value: SortMode; label: string }[] = [
  { value: 'urgency', label: 'Urgency' },
  { value: 'priority', label: 'Priority' },
  { value: 'deadline', label: 'Deadline' },
]

const RATINGS = ['mood', 'energy', 'stress', 'productivity'] as const

function summaryText({ urgent, habits_due, habits_done }: TodayData['summary']): string {
  const parts = []
  if (urgent) parts.push(`${urgent} urgent`)
  if (habits_due) parts.push(`${habits_due} habit${habits_due === 1 ? '' : 's'} left today`)
  if (habits_done) parts.push(`${habits_done} habit${habits_done === 1 ? '' : 's'} done`)
  return parts.join(' · ')
}

export function TodayPage() {
  const today = useToday()
  const [params, setParams] = useSearchParams()
  const sort = (params.get('sort') as SortMode | null) ?? 'urgency'
  const groupId = params.get('group') ?? undefined
  const list = useTodayList({ sort, groupId })
  const groups = useGroups()
  const [logGoalId, setLogGoalId] = useState<string | null>(null)

  const setParam = (key: string, value: string) => {
    const next = new URLSearchParams(params)
    if (value) next.set(key, value)
    else next.delete(key)
    setParams(next, { replace: true })
  }

  const isMobile = useIsMobile()
  const [filtersOpen, setFiltersOpen] = useState(false)
  const activeFilters = Number(sort !== 'urgency') + Number(groupId !== undefined)

  const filters = (
    <>
      <SelectField label="Sort by" value={sort} onChange={(e) => setParam('sort', e.target.value)}>
        {SORTS.map((s) => (
          <option key={s.value} value={s.value}>
            {s.label}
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
    </>
  )

  return (
    <section className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Today</h1>
          <p className="mt-1 text-sm text-fg-muted">{format(parseISODate(today), 'EEEE, MMMM d')}</p>
        </div>
        {isMobile ? (
          <Button variant="secondary" size="touch" onClick={() => setFiltersOpen(true)}>
            <SlidersHorizontal aria-hidden className="size-4" />
            {activeFilters ? `Filters · ${activeFilters}` : 'Filters'}
          </Button>
        ) : (
          <div className="flex gap-3">{filters}</div>
        )}
      </header>
      {isMobile && (
        <Dialog open={filtersOpen} onClose={() => setFiltersOpen(false)} title="Filter today">
          <div className="flex flex-col gap-4">
            {filters}
            <Button size="touch" onClick={() => setFiltersOpen(false)}>
              Done
            </Button>
          </div>
        </Dialog>
      )}
      <InstallPrompt />
      <DemoBanner />
      <TrialBanner />

      {list.isPending ? (
        <Spinner />
      ) : list.isError ? (
        <p role="alert" className="text-sm text-red-300">
          Couldn't load today's list. Refresh to try again.
        </p>
      ) : (
        <>
          <CheckinCard date={today} checkin={list.data.checkin} />
          <EarlyInsight />
          <ModuleSlots slot="TodayPanel" />
          {list.data.items.length === 0 ? (
            <EmptyState
              icon={Sparkles}
              title="Nothing needs you right now"
              description="No active goals are waiting. Add a goal, try sample data to see what Wayfarer does, or enjoy the breathing room."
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
            <div className="flex flex-col gap-3">
              {summaryText(list.data.summary) && (
                <p className="text-sm text-fg-muted">{summaryText(list.data.summary)}</p>
              )}
              <ol aria-label="Prioritized goals" className="flex flex-col gap-2">
                {list.data.items.map((item) => (
                  <TodayItemRow key={item.goal.id} item={item} today={today} onLog={setLogGoalId} />
                ))}
              </ol>
            </div>
          )}
        </>
      )}

      <QuickLogDialog
        open={logGoalId !== null}
        defaultGoalId={logGoalId ?? undefined}
        onClose={() => setLogGoalId(null)}
      />
    </section>
  )
}

function CheckinCard({ date, checkin }: { date: string; checkin: Checkin | null }) {
  const isMobile = useIsMobile()
  const complete = checkin !== null && RATINGS.every((k) => checkin[k] != null)
  const [editing, setEditing] = useState(false)

  if (complete && !editing) {
    return (
      <Card className="flex flex-wrap items-center justify-between gap-3 py-3">
        <span className="flex items-center gap-2 text-sm">
          <CheckCircle2 aria-hidden className="size-4 text-green-400" />
          <span className="font-medium">Checked in</span>
          <span className="text-fg-muted tabular">
            {RATINGS.map((k) => `${k[0].toUpperCase()}${k.slice(1)} ${checkin[k]}`).join(' · ')}
          </span>
        </span>
        <Button variant="ghost" size="sm" aria-label="Edit check-in" onClick={() => setEditing(true)}>
          Edit
        </Button>
      </Card>
    )
  }
  return (
    <Card className="flex flex-col gap-3">
      <div>
        <h2 className="text-sm font-medium">How was today?</h2>
        <p className="text-xs text-fg-muted">Tap a number. It saves as you go.</p>
      </div>
      <CheckinForm date={date} compact large={isMobile} />
    </Card>
  )
}
