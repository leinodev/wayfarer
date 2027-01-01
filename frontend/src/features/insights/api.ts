import { useQuery } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

export type InsightsData = Schemas['InsightsOut']
export type Insight = Schemas['InsightOut']
export type WindowDays = 30 | 90 | 180 | 365

export function useInsights({
  days = 90,
  groupId,
  goalId,
}: {
  days?: WindowDays
  groupId?: string
  goalId?: string
}) {
  const params = new URLSearchParams({ days: String(days) })
  if (groupId) params.set('group_id', groupId)
  if (goalId) params.set('goal_id', goalId)
  return useQuery({
    queryKey: ['insights', { days, groupId, goalId }],
    queryFn: () => api<InsightsData>(`/insights?${params}`),
    // Analysis is heavier than a plain read; writes invalidate it explicitly.
    staleTime: 5 * 60_000,
  })
}
