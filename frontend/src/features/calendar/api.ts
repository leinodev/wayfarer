import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

export type Calendar = Schemas['CalendarOut']
export type CalendarGoal = Schemas['CalendarGoalOut']
export type HabitPeriod = Schemas['HabitPeriodOut']
export type Activity = Schemas['ActivityOut']

/** Every goal or entry mutation invalidates ['calendar'] (see invalidateGoalViews). */
export const calendarKey = (from: string, to: string) => ['calendar', { from, to }] as const

export function useCalendar(from: string, to: string) {
  return useQuery({
    queryKey: calendarKey(from, to),
    queryFn: () => api<Calendar>(`/calendar?from=${from}&to=${to}`),
    placeholderData: keepPreviousData, // paging months keeps the grid on screen
  })
}
