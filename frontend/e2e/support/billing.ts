import { execFileSync } from 'node:child_process'
import path from 'node:path'

const backend = path.resolve(import.meta.dirname, '../../../backend')

/** `python -m app.cli ...` against the dev database; returns what it printed. */
export function cli(...args: string[]): string {
  return execFileSync('uv', ['run', 'python', '-m', 'app.cli', ...args], { cwd: backend, stdio: 'pipe' }).toString()
}

/** `python -m app.cli billing-dev ...` (refused in production). */
export function billingDev(...args: string[]) {
  cli('billing-dev', ...args)
}

/** Move an account past its free trial, onto the Free plan. */
export function endTrial(email: string) {
  billingDev('--end-trial', email)
}

export const STRIPE = `http://localhost:${process.env.E2E_STRIPE_PORT ?? '8791'}`
