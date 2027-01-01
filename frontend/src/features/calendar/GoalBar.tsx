import type { CSSProperties } from 'react'

import { cn } from '@/lib/cn'

import type { CalendarGoal } from './api'
import { barStyle } from './barStyle'
import { goalLabel } from './calendarText'
import type { Topic } from './viewProps'

/** A goal span in the month grid; square edges and arrows show it continues past the week. */
export function MonthBar({
  goal,
  topic,
  left,
  right,
  style,
  onOpen,
}: {
  goal: CalendarGoal
  topic: Topic | undefined
  left: boolean
  right: boolean
  style: CSSProperties
  onOpen: (g: CalendarGoal) => void
}) {
  const continues = left && right ? 'both' : left ? 'left' : right ? 'right' : 'none'
  return (
    <button
      type="button"
      aria-label={goalLabel(goal)}
      data-continues={continues}
      onClick={() => onOpen(goal)}
      style={{ ...barStyle(topic), ...style }}
      className={cn(
        'pointer-events-auto absolute flex h-[19px] items-center gap-1 truncate rounded-md px-1.5 text-left text-[11px] leading-none text-fg hover:brightness-125',
        !left && 'border-l-[3px]',
        left && 'rounded-l-none',
        right && 'rounded-r-none',
        goal.status === 'completed' && 'opacity-60',
        goal.overdue_days > 0 && 'ring-1 ring-red-500/70',
      )}
    >
      {left && <span aria-hidden>‹</span>}
      <span className="truncate">{goal.title}</span>
      {right && (
        <span aria-hidden className="ml-auto">
          ›
        </span>
      )}
    </button>
  )
}
