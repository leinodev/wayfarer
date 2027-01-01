import { useQuery } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

export type TodayData = Schemas['TodayOut']
export type TodayItem = Schemas['TodayItem']
export type SortMode = 'urgency' | 'priority' | 'deadline'

export function useTodayList({ sort, groupId }: { sort: SortMode; groupId?: string }) {
  const params = new URLSearchParams({ sort })
  if (groupId) params.set('group_id', groupId)
  return useQuery({
    queryKey: ['today', { sort, groupId }],
    queryFn: () => api<TodayData>(`/today?${params}`),
  })
}
