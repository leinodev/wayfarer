import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'
import { track } from '@/lib/analytics'
import { browserTimezone, todayIn } from '@/lib/dates'

export type User = Schemas['UserOut']
export type LoginBody = Schemas['LoginIn']
export type RegisterBody = Schemas['RegisterIn']
export type Identity = Schemas['IdentityOut']
export type LinkInfo = Schemas['LinkInfoOut']
type Sent = Schemas['StatusOut']

export const meQueryKey = ['me'] as const

/** The session probe. A 401 here means "signed out", not an error to redirect on. */
export function useMe() {
  return useQuery({
    queryKey: meQueryKey,
    queryFn: () => api<User>('/users/me'),
    retry: false,
    staleTime: 5 * 60_000,
    meta: { skipAuthRedirect: true },
  })
}

export function useLogin() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: LoginBody) => api<User>('/auth/login', { method: 'POST', json: body }),
    meta: { skipAuthRedirect: true },
    onSuccess: (user) => qc.setQueryData(meQueryKey, user),
  })
}

/** Sends a link to finish signing up; answers the same whatever the address. */
export function useRegister() {
  return useMutation({
    mutationFn: (body: RegisterBody) => api<Sent>('/auth/register', { method: 'POST', json: body }),
    meta: { skipAuthRedirect: true },
    onSuccess: () => track('signup-requested'),
  })
}

/** Signs the user in with the response, so the next page starts signed in. */
function useSignInWith<TBody>(path: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: TBody) => api<User>(path, { method: 'POST', json: body }),
    meta: { skipAuthRedirect: true },
    onSuccess: (user) => qc.setQueryData(meQueryKey, user),
  })
}

export function useCompleteSignup() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['CompleteSignupIn']) => api<User>('/auth/register/complete', { method: 'POST', json: body }),
    meta: { skipAuthRedirect: true },
    onSuccess: (user) => {
      track('signup-completed')
      qc.setQueryData(meQueryKey, user)
    },
  })
}
export const useResetPassword = () => useSignInWith<Schemas['ResetPasswordIn']>('/auth/password/reset')
export const useConfirmEmail = () => useSignInWith<Schemas['TokenIn']>('/auth/email/confirm')
export const useLinkAccount = () => useSignInWith<Schemas['LinkAccountIn']>('/auth/oauth/link')

export function useForgotPassword() {
  return useMutation({
    mutationFn: (body: Schemas['EmailIn']) =>
      api<Sent>('/auth/password/forgot', { method: 'POST', json: body }),
    meta: { skipAuthRedirect: true },
  })
}

export function useVerifyEmail() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['TokenIn']) => api<Sent>('/auth/verify', { method: 'POST', json: body }),
    meta: { skipAuthRedirect: true },
    onSuccess: () => qc.invalidateQueries({ queryKey: meQueryKey }),
  })
}

export function useResendVerification() {
  return useMutation({
    mutationFn: () => api<Sent>('/auth/verify/resend', { method: 'POST' }),
  })
}

export function useLinkInfo(token: string | null) {
  return useQuery({
    queryKey: ['link-info', token],
    queryFn: () => api<LinkInfo>('/auth/oauth/link/info', { method: 'POST', json: { token } }),
    enabled: token !== null,
    retry: false,
    staleTime: Infinity,
    meta: { skipAuthRedirect: true },
  })
}

export function useUpdateMe() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['UserUpdate']) => api<User>('/users/me', { method: 'PATCH', json: body }),
    onSuccess: (user) => qc.setQueryData(meQueryKey, user),
  })
}

export function useChangeEmail() {
  return useMutation({
    mutationFn: (body: Schemas['EmailChangeIn']) =>
      api<Sent>('/users/me/email', { method: 'POST', json: body }),
  })
}

export function useChangePassword() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['PasswordChangeIn']) =>
      api<void>('/users/me/password', { method: 'POST', json: body }),
    onSuccess: () => qc.invalidateQueries({ queryKey: meQueryKey }),
  })
}

export const identitiesQueryKey = ['identities'] as const

export function useIdentities() {
  return useQuery({
    queryKey: identitiesQueryKey,
    queryFn: () => api<Identity[]>('/users/me/identities'),
  })
}

export function useUnlinkIdentity() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (provider: string) =>
      api<void>(`/users/me/identities/${provider}`, { method: 'DELETE' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: identitiesQueryKey }),
  })
}

/** "Sign out everywhere": ends every session, this one included. */
export function useRevokeSessions() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/auth/sessions/revoke', { method: 'POST' }),
    meta: { skipAuthRedirect: true },
    onSuccess: () => qc.clear(),
  })
}

export function useLogout() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>('/auth/logout', { method: 'POST' }),
    meta: { skipAuthRedirect: true },
    onSettled: () => qc.clear(),
  })
}

/** Today's date (`yyyy-MM-dd`) in the signed-in user's timezone. */
export function useToday(): string {
  const me = useMe()
  return todayIn(me.data?.timezone ?? browserTimezone())
}

export type DeletionResult = Schemas['DeletionOut']

/** Schedules the deletion (then the session is over), or emails a link to accounts without a password. */
export function useRequestDeletion() {
  return useMutation({
    mutationFn: (body: Schemas['DeletionIn']) =>
      api<DeletionResult>('/users/me/deletion', { method: 'POST', json: body }),
  })
}

export function useCancelDeletion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<User>('/users/me/deletion', { method: 'DELETE' }),
    onSuccess: (user) => qc.setQueryData(meQueryKey, user),
  })
}

/** The emailed link of accounts without a password; the session ends like any scheduling. */
export function useConfirmDeletion() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['TokenIn']) =>
      api<DeletionResult>('/auth/deletion/confirm', { method: 'POST', json: body }),
    meta: { skipAuthRedirect: true },
    onSuccess: () => qc.removeQueries({ queryKey: meQueryKey }),
  })
}

export function useCancelDeletionLink() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: Schemas['TokenIn']) => api<Sent>('/auth/deletion/cancel', { method: 'POST', json: body }),
    meta: { skipAuthRedirect: true },
    onSuccess: () => qc.invalidateQueries({ queryKey: meQueryKey }),
  })
}
