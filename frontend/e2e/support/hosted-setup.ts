import { billingDev, cli } from './billing'

/**
 * Founder seats start unsold on every run (the counter lives in the shared dev database), and
 * the run gets a fresh invite code for its sign-ups. Tests read it from E2E_INVITE_CODE, which
 * signUp() fills in when the server asks for one.
 */
export default function setup() {
  billingDev('--reset-founders')
  const out = cli('invites', 'create', '--count', '1', '--uses', '500', '--days', '1', '--note', 'e2e')
  process.env.E2E_INVITE_CODE = out.trim().split(/\s+/).at(-1)
}
