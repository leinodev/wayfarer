import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

export type Group = Schemas['GroupOut']
export type GroupIn = Schemas['GroupIn']
export type GroupUpdate = Schemas['GroupUpdate']

export const groupsKey = ['groups'] as const

export function useGroups() {
  return useQuery({ queryKey: groupsKey, queryFn: () => api<Group[]>('/groups') })
}

export function useCreateGroup() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: GroupIn) => api<Group>('/groups', { method: 'POST', json: body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: groupsKey }),
  })
}

export function useUpdateGroup() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...body }: GroupUpdate & { id: string }) =>
      api<Group>(`/groups/${id}`, { method: 'PATCH', json: body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: groupsKey }),
  })
}

export function useDeleteGroup() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`/groups/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: groupsKey })
      void qc.invalidateQueries({ queryKey: ['goals'] })
      void qc.invalidateQueries({ queryKey: ['today'] })
    },
  })
}

export function useReorderGroups() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (ids: string[]) =>
      api<Group[]>('/groups/reorder', { method: 'POST', json: { ids } }),
    onSuccess: (groups) => qc.setQueryData(groupsKey, groups),
  })
}
