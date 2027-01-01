import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

export type NotificationPrefs = Schemas['NotificationPrefsOut']
export type NotificationPrefsIn = Schemas['NotificationPrefsIn']

const prefsKey = ['notification-prefs'] as const

export function useNotificationPrefs() {
  return useQuery({ queryKey: prefsKey, queryFn: () => api<NotificationPrefs>('/notifications/prefs') })
}

export function useSaveNotificationPrefs() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: NotificationPrefsIn) =>
      api<NotificationPrefs>('/notifications/prefs', { method: 'PUT', json: body }),
    onSuccess: (prefs) => qc.setQueryData(prefsKey, prefs),
  })
}

export function useSendTestNotification() {
  return useMutation({
    mutationFn: () => api<Schemas['TestSendOut']>('/notifications/test', { method: 'POST' }),
  })
}

export function useUnsubscribe() {
  return useMutation({
    mutationFn: (token: string) =>
      api<{ status: string }>(`/notifications/unsubscribe?token=${encodeURIComponent(token)}`, { method: 'POST' }),
  })
}
