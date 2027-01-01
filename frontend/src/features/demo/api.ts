import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

const demoKey = ['demo'] as const

export function useDemo() {
  return useQuery({ queryKey: demoKey, queryFn: () => api<Schemas['DemoOut']>('/demo') })
}

/** Sample data touches every page: refetch everything once it is added or removed. */
function useRefreshAll() {
  const qc = useQueryClient()
  return () => qc.invalidateQueries()
}

export function useCreateDemo() {
  const refresh = useRefreshAll()
  return useMutation({
    mutationFn: () => api<Schemas['DemoOut']>('/demo', { method: 'POST' }),
    onSuccess: refresh,
  })
}

export function useRemoveDemo() {
  const refresh = useRefreshAll()
  return useMutation({
    mutationFn: () => api<void>('/demo', { method: 'DELETE' }),
    onSuccess: refresh,
  })
}
