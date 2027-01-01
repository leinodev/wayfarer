import type { Schemas } from '@/api/client'

export type GroupColor = Schemas['GroupIn']['color'] & string

export const GROUP_COLORS: GroupColor[] = [
  'green',
  'red',
  'teal',
  'sky',
  'violet',
  'amber',
  'rose',
  'slate',
]

/** Background utility for each palette key (tokens live in styles/theme.css). */
export const groupSwatch: Record<GroupColor, string> = {
  green: 'bg-green-500',
  red: 'bg-red-500',
  teal: 'bg-teal',
  sky: 'bg-sky',
  violet: 'bg-violet',
  amber: 'bg-amber-400',
  rose: 'bg-rose',
  slate: 'bg-slate',
}

/** The same palette as SVG fills (tokens are CSS variables from styles/theme.css). */
export const groupFill: Record<GroupColor, string> = {
  green: 'var(--color-green-500)',
  red: 'var(--color-red-500)',
  teal: 'var(--color-teal)',
  sky: 'var(--color-sky)',
  violet: 'var(--color-violet)',
  amber: 'var(--color-amber-400)',
  rose: 'var(--color-rose)',
  slate: 'var(--color-slate)',
}
