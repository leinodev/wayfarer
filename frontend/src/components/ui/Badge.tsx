import type { HTMLAttributes, ReactNode } from 'react'

import { cn } from '@/lib/cn'
import type { Tone } from '@/lib/format'

const tones: Record<Tone, string> = {
  danger: 'bg-red-900 text-red-300',
  warn: 'bg-amber-900 text-amber-400',
  good: 'bg-green-900 text-green-300',
  neutral: 'bg-surface-3 text-fg-muted',
}

export function Badge({
  tone = 'neutral',
  children,
  className,
  ...rest
}: {
  tone?: Tone
  children: ReactNode
  className?: string
} & Omit<HTMLAttributes<HTMLSpanElement>, 'children' | 'className'>) {
  return (
    <span
      {...rest}
      className={cn(
        'inline-flex items-center gap-1 rounded-md px-2 py-0.5 text-xs font-medium whitespace-nowrap',
        tones[tone],
        className,
      )}
    >
      {children}
    </span>
  )
}
