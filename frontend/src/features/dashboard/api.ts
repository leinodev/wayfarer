import { useQuery } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'
import type { WindowDays } from '@/features/insights/api'

export type Dashboard = Schemas['DashboardOut']
export type Burnup = Schemas['BurnupOut']

export function useDashboard({ days, groupId }: { days: WindowDays; groupId?: string }) {
  const params = new URLSearchParams({ days: String(days) })
  if (groupId) params.set('group_id', groupId)
  return useQuery({
    queryKey: ['dashboard', { days, groupId }],
    queryFn: () => api<Dashboard>(`/dashboard?${params}`),
    staleTime: 5 * 60_000,
  })
}

export function useBurnup(goalId: string | undefined) {
  return useQuery({
    queryKey: ['burnup', goalId],
    queryFn: () => api<Burnup>(`/dashboard/burnup/${goalId}`),
    enabled: Boolean(goalId),
  })
}
