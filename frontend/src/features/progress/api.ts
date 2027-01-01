import { useMutation, useQuery, useQueryClient, type QueryClient, type QueryKey } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'
import { invalidateGoalViews } from '@/features/goals/api'

export type Entry = Schemas['EntryOut']
export type EntryWrite = Schemas['EntryWriteOut']

export const entryKeys = {
  goal: (goalId: string) => ['entries', goalId] as const,
  range: (goalId: string, from: string, to: string) => ['entries', goalId, from, to] as const,
}

export function useEntries(goalId: string, { from, to }: { from: string; to: string }) {
  return useQuery({
    queryKey: entryKeys.range(goalId, from, to),
    queryFn: () => api<Entry[]>(`/goals/${goalId}/entries?from=${from}&to=${to}`),
  })
}

type Snapshot = [QueryKey, Entry[] | undefined][]

/** Apply an entry change to every cached range of this goal that contains the day. */
function patchCachedEntries(qc: QueryClient, goalId: string, day: string, next: Entry | null) {
  for (const [key, list] of qc.getQueriesData<Entry[]>({ queryKey: entryKeys.goal(goalId) })) {
    const [, , from, to] = key as [string, string, string, string]
    if (!list || day < from || day > to) continue
    const rest = list.filter((e) => e.entry_date !== day)
    const updated = next ? [...rest, next] : rest
    qc.setQueryData(key, updated.sort((a, b) => b.entry_date.localeCompare(a.entry_date)))
  }
}

function useEntryMutation<V extends { date: string }, R>(
  goalId: string,
  request: (v: V) => Promise<R>,
  optimistic: (v: V) => Entry | null,
) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: request,
    onMutate: async (v: V) => {
      await qc.cancelQueries({ queryKey: entryKeys.goal(goalId) })
      const previous: Snapshot = qc.getQueriesData<Entry[]>({ queryKey: entryKeys.goal(goalId) })
      patchCachedEntries(qc, goalId, v.date, optimistic(v))
      return { previous }
    },
    onError: (_err, _v, ctx) => ctx?.previous.forEach(([key, data]) => qc.setQueryData(key, data)),
    onSettled: () => {
      void qc.invalidateQueries({ queryKey: entryKeys.goal(goalId) })
      invalidateGoalViews(qc, goalId, { structural: false })
    },
  })
}

type SetVars = { date: string; value: number; note: string | null }

/** Set a day's value (0 removes it). Updates the history immediately, rolls back on failure. */
export function useSetEntry(goalId: string) {
  return useEntryMutation<SetVars, EntryWrite | undefined>(
    goalId,
    ({ date, value, note }) =>
      api(`/goals/${goalId}/entries/${date}`, { method: 'PUT', json: { value, note } }),
    ({ date, value, note }) => (value === 0 ? null : { entry_date: date, value, note }),
  )
}

export function useDeleteEntry(goalId: string) {
  return useEntryMutation<{ date: string }, void>(
    goalId,
    ({ date }) => api(`/goals/${goalId}/entries/${date}`, { method: 'DELETE' }),
    () => null,
  )
}

type IncrementVars = { goalId: string; date: string; delta: number; note: string | null }

/** Add to a day's value for any goal (quick logging). */
export function useIncrementEntry() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ goalId, date, delta, note }: IncrementVars) =>
      api<EntryWrite | undefined>(`/goals/${goalId}/entries/${date}/increment`, {
        method: 'POST',
        json: { delta, note },
      }),
    onSuccess: (_data, { goalId }) => {
      void qc.invalidateQueries({ queryKey: entryKeys.goal(goalId) })
      invalidateGoalViews(qc, goalId, { structural: false })
    },
  })
}
