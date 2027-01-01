import {
  CalendarDays,
  CalendarX,
  ChevronDown,
  Flame,
  GitCompare,
  Hourglass,
  Moon,
  TrendingDown,
  TrendingUp,
  Zap,
  type LucideIcon,
} from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router'

import { cn } from '@/lib/cn'

import type { Insight } from './api'
import { MiniChart } from './MiniChart'

const KIND: Record<string, { label: string; icon: LucideIcon }> = {
  gap: { label: 'Gap', icon: CalendarX },
  streak: { label: 'Streak', icon: Flame },
  weekday: { label: 'Pattern', icon: CalendarDays },
  trend: { label: 'Trend', icon: TrendingUp },
  forecast: { label: 'Forecast', icon: Hourglass },
  neglect: { label: 'Neglected', icon: Moon },
  correlation: { label: 'Correlation', icon: GitCompare },
  driver: { label: 'Driver', icon: Zap },
}

const SEVERITY: Record<string, { label: string; strip: string; text: string }> = {
  critical: { label: 'Critical', strip: 'bg-red-500', text: 'text-red-300' },
  warning: { label: 'Heads-up', strip: 'bg-amber-400', text: 'text-amber-400' },
  positive: { label: 'Win', strip: 'bg-green-500', text: 'text-green-300' },
  info: { label: 'Info', strip: 'bg-border-strong', text: 'text-fg-muted' },
}

const EVIDENCE: Record<string, string> = {
  n: 'Days compared',
  effect: 'Effect size',
  mean_with: 'Average with',
  mean_without: 'Average without',
  p_with: 'Rate with',
  p_without: 'Rate without',
  p: 'p-value',
  q: 'False-discovery q',
  lag: 'Timing',
  test: 'Test',
  length: 'Length',
  usual_p90: 'Usual gap (90th percentile)',
  best: 'Best in window',
  weekday: 'Weekday',
  worst_rate: 'Rate on that day',
  other_rate: 'Rate on other days',
  rate: 'Recent pace per day',
  required: 'Needed pace per day',
  remaining: 'Remaining',
  days_left: 'Days left',
  projected_finish: 'Projected finish',
  idle_days: 'Days idle',
  last_activity: 'Last activity',
  change_per_4_weeks: 'Change per 4 weeks',
  weeks: 'Weeks analysed',
  periods: 'Periods analysed',
  start: 'From',
  end: 'To',
}
const PERCENT_KEYS = new Set(['p_with', 'p_without', 'worst_rate', 'other_rate'])

function formatEvidence(key: string, value: unknown): string {
  if (key === 'lag') return value === 1 ? 'Next day' : 'Same day'
  if (typeof value === 'number') {
    if (PERCENT_KEYS.has(key)) return `${Math.round(value * 100)}%`
    return new Intl.NumberFormat('en-US', { maximumFractionDigits: 3 }).format(value)
  }
  return String(value ?? '—')
}

export function InsightCard({ insight, showGoalLink = true }: { insight: Insight; showGoalLink?: boolean }) {
  const [open, setOpen] = useState(false)
  const id = useId()
  const kind = KIND[insight.kind] ?? KIND.gap
  const severity = SEVERITY[insight.severity_label] ?? SEVERITY.info
  const Icon = insight.kind === 'trend' && insight.severity_label === 'warning' ? TrendingDown : kind.icon
  const evidence = Object.entries(insight.evidence).filter(([k]) => k in EVIDENCE)
  const goalId = insight.goal_ids[0]

  return (
    <article
      aria-labelledby={`${id}-title`}
      className="relative flex flex-col gap-3 overflow-hidden rounded-[10px] border border-border bg-surface p-4 pl-5"
    >
      <span aria-hidden className={cn('absolute inset-y-0 left-0 w-1', severity.strip)} />
      <div className="flex items-center gap-2 text-xs">
        <Icon aria-hidden className={cn('size-3.5', severity.text)} />
        <span className="font-medium tracking-wide text-fg-muted uppercase">{kind.label}</span>
        <span className={cn('ml-auto', severity.text)}>{severity.label}</span>
      </div>
      <div className="flex items-start justify-between gap-4">
        <div className="flex min-w-0 flex-col gap-1">
          <h3 id={`${id}-title`} className="font-medium">
            {insight.title}
          </h3>
          <p className="text-sm text-fg-muted">{insight.detail}</p>
        </div>
        {insight.chart && <MiniChart chart={insight.chart as Parameters<typeof MiniChart>[0]['chart']} />}
      </div>
      <div className="flex items-center gap-4 text-xs">
        {evidence.length > 0 && (
          <button
            type="button"
            aria-expanded={open}
            aria-controls={`${id}-evidence`}
            onClick={() => setOpen((o) => !o)}
            className="flex items-center gap-1 text-fg-muted hover:text-fg"
          >
            <ChevronDown aria-hidden className={cn('size-3.5 transition-transform', open && 'rotate-180')} />
            Evidence
          </button>
        )}
        {showGoalLink && goalId && (
          <Link to={`/goals/${goalId}`} className="text-green-400 hover:text-green-300">
            Open goal
          </Link>
        )}
      </div>
      {open && (
        <dl id={`${id}-evidence`} className="grid grid-cols-2 gap-x-6 gap-y-2 rounded-lg bg-surface-2 p-3 text-xs sm:grid-cols-3">
          {evidence.map(([key, value]) => (
            <div key={key} className="flex flex-col gap-0.5">
              <dt id={`${id}-${key}`} className="text-fg-faint">
                {EVIDENCE[key]}
              </dt>
              <dd aria-labelledby={`${id}-${key}`} className="tabular">
                {formatEvidence(key, value)}
              </dd>
            </div>
          ))}
        </dl>
      )}
    </article>
  )
}
