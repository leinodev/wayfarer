import { ApiError, errorMessage } from '@/api/client'

/** Why a link didn't work: expired or used links get one plain sentence. */
export function linkProblem(error: unknown): string {
  if (error instanceof ApiError && error.code === 'link_expired') return error.message
  return errorMessage(error)
}

export const INCOMPLETE_LINK =
  'This link is incomplete. Open it again from the email, or ask for a new one.'
