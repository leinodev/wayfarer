import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

export type Goal = Schemas['GoalOut']
export type GoalDetail = Schemas['GoalDetailOut']
export type GoalIn = Schemas['GoalIn']
export type GoalUpdate = Schemas['GoalUpdate']
export type Step = Schemas['StepOut']
export type GoalRef = Schemas['GoalRef']
export type Link = Schemas['LinkOut']
export type LinkIn = Schemas['LinkIn']

export type GoalFilters = { groupId?: string; status?: Goal['status']; kind?: Goal['kind'] }

export const goalKeys = {
  all: ['goals'] as const,
  list: (filters: GoalFilters) => ['goals', filters] as const,
  detail: (id: string) => ['goal', id] as const,
}

/**
 * Everything that shows goal progress must refresh after a goal, step, entry or link changes.
 * Every goal detail too: subtasks, ancestors and links show other goals (only the open one
 * refetches). The graph is a whole-graph query plus a layout, so it refetches only when the
 * structure changes (`structural`: goals or links); progress changes just mark it stale.
 */
export function invalidateGoalViews(qc: QueryClient, goalId?: string, { structural = true } = {}) {
  void qc.invalidateQueries({ queryKey: goalKeys.all })
  void qc.invalidateQueries({ queryKey: ['goal'] })
  void qc.invalidateQueries(structural ? { queryKey: ['graph'] } : { queryKey: ['graph'], refetchType: 'none' })
  void qc.invalidateQueries({ queryKey: ['groups'] })
  void qc.invalidateQueries({ queryKey: ['today'] })
  void qc.invalidateQueries({ queryKey: ['insights'] })
  void qc.invalidateQueries({ queryKey: ['dashboard'] })
  void qc.invalidateQueries({ queryKey: ['burnup'] })
  void qc.invalidateQueries({ queryKey: ['calendar'] })
  if (goalId) void qc.invalidateQueries({ queryKey: goalKeys.detail(goalId) })
}

export function useGoals(filters: GoalFilters, enabled = true) {
  const params = new URLSearchParams()
  if (filters.groupId) params.set('group_id', filters.groupId)
  if (filters.status) params.set('status', filters.status)
  if (filters.kind) params.set('kind', filters.kind)
  const qs = params.toString()
  return useQuery({
    queryKey: goalKeys.list(filters),
    queryFn: () => api<Goal[]>(`/goals${qs ? `?${qs}` : ''}`),
    enabled,
  })
}

export function useGoal(id: string) {
  return useQuery({ queryKey: goalKeys.detail(id), queryFn: () => api<GoalDetail>(`/goals/${id}`) })
}

export function useCreateGoal() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: GoalIn) => api<GoalDetail>('/goals', { method: 'POST', json: body }),
    onSuccess: (goal) => {
      qc.setQueryData(goalKeys.detail(goal.id), goal)
      invalidateGoalViews(qc)
    },
  })
}

export function useUpdateGoal(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: GoalUpdate) =>
      api<GoalDetail>(`/goals/${id}`, { method: 'PATCH', json: body }),
    onSuccess: (goal) => {
      qc.setQueryData(goalKeys.detail(id), goal)
      invalidateGoalViews(qc)
    },
  })
}

export function useDeleteGoal(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>(`/goals/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      qc.removeQueries({ queryKey: goalKeys.detail(id) })
      invalidateGoalViews(qc)
    },
  })
}

export function useAddStep(goalId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (title: string) =>
      api<Step>(`/goals/${goalId}/steps`, { method: 'POST', json: { title } }),
    onSuccess: () => invalidateGoalViews(qc, goalId, { structural: false }),
  })
}

export function useUpdateStep(goalId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ stepId, ...body }: { stepId: string; title?: string; done?: boolean }) =>
      api<Step>(`/goals/${goalId}/steps/${stepId}`, { method: 'PATCH', json: body }),
    onSuccess: () => invalidateGoalViews(qc, goalId, { structural: false }),
  })
}

export function useDeleteStep(goalId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (stepId: string) =>
      api<void>(`/goals/${goalId}/steps/${stepId}`, { method: 'DELETE' }),
    onSuccess: () => invalidateGoalViews(qc, goalId, { structural: false }),
  })
}

export function useCreateLink(goalId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: LinkIn) => api<Link>(`/goals/${goalId}/links`, { method: 'POST', json: body }),
    onSuccess: () => invalidateGoalViews(qc, goalId),
  })
}

export function useDeleteLink(goalId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (linkId: string) => api<void>(`/goals/${goalId}/links/${linkId}`, { method: 'DELETE' }),
    onSuccess: () => invalidateGoalViews(qc, goalId),
  })
}
