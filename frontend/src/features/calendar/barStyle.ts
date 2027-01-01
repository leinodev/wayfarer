import type { CSSProperties } from 'react'

import { groupFill } from '@/features/groups/groupColors'

import type { Topic } from './viewProps'

/** Group colour as a translucent fill with a solid accent, for bars on dark surfaces. */
export function barStyle(topic: Topic | undefined): CSSProperties {
  const solid = topic ? groupFill[topic.color] : 'var(--color-slate)'
  return {
    background: `color-mix(in oklab, ${solid} 26%, transparent)`,
    borderColor: solid,
  }
}
