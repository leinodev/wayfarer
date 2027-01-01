import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'
import { meQueryKey, type User } from '@/features/auth/api'
import { track } from '@/lib/analytics'

export type Template = Schemas['TemplateOut']
export type OnboardingIn = Schemas['OnboardingIn']
export type OnboardingOut = Schemas['OnboardingOut']

export function useTemplates() {
  return useQuery({ queryKey: ['onboarding-templates'], queryFn: () => api<Template[]>('/onboarding/templates'), staleTime: Infinity })
}

/** Mark the session onboarded at once, so RequireAuth stops sending the user to /welcome. */
function useMarkOnboarded() {
  const qc = useQueryClient()
  return () => {
    qc.setQueryData<User>(meQueryKey, (me) => (me ? { ...me, onboarded: true } : me))
    void qc.invalidateQueries({ predicate: (q) => q.queryKey[0] !== meQueryKey[0] })
  }
}

export function useCompleteOnboarding() {
  const done = useMarkOnboarded()
  return useMutation({
    mutationFn: (body: OnboardingIn) => api<OnboardingOut>('/onboarding/complete', { method: 'POST', json: body }),
    onSuccess: () => {
      track('onboarding-finished')
      return done()
    },
  })
}

export function useSkipOnboarding() {
  const done = useMarkOnboarded()
  return useMutation({
    mutationFn: () => api<void>('/onboarding/skip', { method: 'POST' }),
    onSuccess: done,
  })
}
