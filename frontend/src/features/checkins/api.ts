import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, ApiError, type Schemas } from '@/api/client'

export type Checkin = Schemas['CheckinOut']
/** What the UI sends: the check-in without its date (numbers, never strings). */
export type CheckinBody = Omit<Checkin, 'checkin_date'>

export const checkinKeys = {
  all: ['checkins'] as const,
  day: (date: string) => ['checkin', date] as const,
  range: (from: string, to: string) => ['checkins', from, to] as const,
}

/** The day's check-in, or null if there isn't one yet. */
export function useCheckin(date: string) {
  return useQuery({
    queryKey: checkinKeys.day(date),
    queryFn: () =>
      api<Checkin>(`/checkins/${date}`).catch((err: unknown) => {
        if (err instanceof ApiError && err.status === 404) return null
        throw err
      }),
  })
}

export function useCheckins({ from, to }: { from: string; to: string }) {
  return useQuery({
    queryKey: checkinKeys.range(from, to),
    queryFn: () => api<Checkin[]>(`/checkins?from=${from}&to=${to}`),
  })
}

/**
 * Save the whole check-in. The form updates at once and rolls back if the save fails.
 * Ratings are tapped faster than the server answers, so saves of one day run one after another
 * (same scope: the server never applies an older body last), and a save's answer only replaces
 * the form when no newer save is waiting (it would undo ratings tapped since).
 */
export function useSaveCheckin(date: string) {
  const qc = useQueryClient()
  const key = checkinKeys.day(date)
  const mutationKey = ['checkin-save', date]
  return useMutation({
    mutationKey,
    scope: { id: `checkin-save-${date}` },
    mutationFn: (body: CheckinBody) => api<Checkin>(`/checkins/${date}`, { method: 'PUT', json: body }),
    onMutate: async (body) => {
      await qc.cancelQueries({ queryKey: key })
      const previous = qc.getQueryData<Checkin | null>(key)
      qc.setQueryData<Checkin>(key, { checkin_date: date, ...emptyCheckin(), ...body })
      return { previous }
    },
    onError: (_err, _body, ctx) => qc.setQueryData(key, ctx?.previous ?? null),
    onSuccess: (saved) => {
      // This save still counts as pending here; more than one means newer taps are queued.
      if (qc.isMutating({ mutationKey }) <= 1) qc.setQueryData(key, saved)
      void qc.invalidateQueries({ queryKey: checkinKeys.all })
      void qc.invalidateQueries({ queryKey: ['today'] })
      void qc.invalidateQueries({ queryKey: ['insights'] })
      void qc.invalidateQueries({ queryKey: ['dashboard'] })
    },
  })
}

export function emptyCheckin(): CheckinBody {
  return { mood: null, energy: null, stress: null, productivity: null, sleep_hours: null, note: null }
}
