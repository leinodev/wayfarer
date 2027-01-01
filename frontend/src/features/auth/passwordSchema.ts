import { z } from 'zod'

/** The server's rule for new passwords: 10 to 128 characters. */
export const passwordSchema = z
  .string()
  .min(10, { error: 'Use at least 10 characters' })
  .max(128, { error: 'Use at most 128 characters' })
