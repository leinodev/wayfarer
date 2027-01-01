import { Flag, Repeat, Target, type LucideIcon } from 'lucide-react'

import type { Schemas } from '@/api/client'
import type { Tone } from '@/lib/format'

export type GoalKind = Schemas['GoalKind']
export type Cadence = Schemas['Cadence']
export type Effort = Schemas['Effort']

export const KINDS: { value: GoalKind; label: string; icon: LucideIcon; hint: string }[] = [
  { value: 'milestone', label: 'Milestone', icon: Flag, hint: 'A one-off outcome with steps' },
  { value: 'target', label: 'Target', icon: Target, hint: 'Reach an amount (30 applications)' },
  { value: 'habit', label: 'Habit', icon: Repeat, hint: 'Repeat on a rhythm (4× a week)' },
]

export const kindMeta = (kind: GoalKind) => KINDS.find((k) => k.value === kind) ?? KINDS[1]

export const PRIORITIES: { value: number; label: string; tone: Tone }[] = [
  { value: 1, label: 'Critical', tone: 'danger' },
  { value: 2, label: 'High', tone: 'warn' },
  { value: 3, label: 'Medium', tone: 'neutral' },
  { value: 4, label: 'Low', tone: 'neutral' },
]

export const priorityMeta = (p: number) => PRIORITIES.find((x) => x.value === p) ?? PRIORITIES[2]

export const CADENCES: { value: Cadence; label: string; period: string }[] = [
  { value: 'daily', label: 'Daily', period: 'day' },
  { value: 'weekly', label: 'Weekly', period: 'week' },
  { value: 'monthly', label: 'Monthly', period: 'month' },
]

export const MAX_DAYS_PER_PERIOD: Record<Cadence, number> = { daily: 1, weekly: 7, monthly: 31 }

export const EFFORTS: { value: Effort; label: string }[] = [
  { value: 'S', label: 'Small' },
  { value: 'M', label: 'Medium' },
  { value: 'L', label: 'Large' },
]

/** Left-edge priority bar colour (design system: P1 red → P4 muted). */
export const priorityBar: Record<number, string> = {
  1: 'bg-red-500',
  2: 'bg-red-400/60',
  3: 'bg-fg-faint',
  4: 'bg-border-strong',
}
