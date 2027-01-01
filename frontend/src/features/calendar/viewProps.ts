import type { GroupColor } from '@/features/groups/groupColors'
import type { ExtraLayer } from '@/modules/types'

import type { CalendarGoal, Calendar } from './api'
import type { TimelineZoom } from './calendarDates'
import type { RowGrouping } from './calendarModel'

export type Topic = { name: string; color: GroupColor }

/** What every calendar view receives: already-filtered data plus navigation callbacks. */
export type ViewProps = {
  cal: Calendar
  /** The anchor date of the view (ISO). */
  date: string
  today: string
  zoom: TimelineZoom
  by: RowGrouping
  topics: Map<string, Topic>
  onOpenGoal: (goal: CalendarGoal) => void
  onOpenDay: (date: string) => void
  onOpenMonth: (date: string) => void
  /** Entries from enabled module layers (month, week and day views draw them). */
  extras?: ExtraLayer[]
}
