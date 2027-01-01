import type { Schemas } from '@/api/client'
import type { Tone } from '@/lib/format'

export type GoalStatus = Schemas['GoalStatus']

type Meta = { label: string; tone: Tone; needsComment: boolean }

/** One source for how every view names and colours a status. */
export const STATUS_META: Record<GoalStatus, Meta> = {
  active: { label: 'Active', tone: 'neutral', needsComment: false },
  paused: { label: 'Paused', tone: 'neutral', needsComment: false },
  blocked: { label: 'Blocked', tone: 'warn', needsComment: true },
  completed: { label: 'Completed', tone: 'good', needsComment: false },
  cancelled: { label: 'Cancelled', tone: 'neutral', needsComment: true },
  failed: { label: 'Failed', tone: 'danger', needsComment: true },
}

/** Still to be done (the backend's OPEN_STATUSES). */
export const OPEN_STATUSES: ReadonlySet<GoalStatus> = new Set(['active', 'paused', 'blocked'])

export const STATUS_ORDER: GoalStatus[] = ['active', 'paused', 'blocked', 'completed', 'cancelled', 'failed']
