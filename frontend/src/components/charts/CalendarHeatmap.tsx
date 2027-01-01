import { format, getISODay } from 'date-fns'
import type { KeyboardEvent } from 'react'

import { parseISODate } from '@/lib/dates'

import { heatBucket, SEQUENTIAL } from './chartTheme'

const CELL = 12
const GAP = 3
const LEFT = 26
const TOP = 16
const ROW_LABELS: [number, string][] = [
  [0, 'Mon'],
  [2, 'Wed'],
  [4, 'Fri'],
]

type Day = { date: string; count: number; value: number }

function describe(day: Day): string {
  const when = format(parseISODate(day.date), 'MMM d')
  if (!day.count) return `${when}: nothing logged`
  return `${when}: ${day.count} goal${day.count === 1 ? '' : 's'} moved`
}

/**
 * GitHub-style activity grid: columns are weeks (Mon–Sun), brightness = goals moved that day.
 * With `onSelect`, every cell becomes a keyboard-operable button.
 */
export function CalendarHeatmap({ days, onSelect }: { days: Day[]; onSelect?: (date: string) => void }) {
  if (days.length === 0) return null
  const max = Math.max(...days.map((d) => d.count), 0)
  const offset = getISODay(parseISODate(days[0].date)) - 1
  const weeks = Math.ceil((days.length + offset) / 7)
  const width = LEFT + weeks * (CELL + GAP)
  const height = TOP + 7 * (CELL + GAP)

  const months: { x: number; label: string }[] = []
  days.forEach((day, i) => {
    const d = parseISODate(day.date)
    if (d.getDate() === 1 || i === 0) {
      months.push({ x: LEFT + Math.floor((i + offset) / 7) * (CELL + GAP), label: format(d, 'MMM') })
    }
  })

  return (
    <div className="flex flex-col gap-2">
      <div className="overflow-x-auto pb-1">
        <svg width={width} height={height} className="block" aria-label="Activity by day">
          {months.map((m) => (
            <text key={`${m.label}-${m.x}`} x={m.x} y={10} className="fill-fg-faint text-[10px]">
              {m.label}
            </text>
          ))}
          {ROW_LABELS.map(([row, label]) => (
            <text key={label} x={0} y={TOP + row * (CELL + GAP) + CELL - 2} className="fill-fg-faint text-[9px]">
              {label}
            </text>
          ))}
          {days.map((day, i) => {
            const slot = i + offset
            const label = describe(day)
            return (
              <rect
                key={day.date}
                aria-label={label}
                {...(onSelect
                  ? {
                      role: 'button',
                      tabIndex: 0,
                      className: 'cursor-pointer focus:outline-2 focus:outline-green-400',
                      onClick: () => onSelect(day.date),
                      onKeyDown: (e: KeyboardEvent<SVGRectElement>) => {
                        if (e.key === 'Enter' || e.key === ' ') {
                          e.preventDefault()
                          onSelect(day.date)
                        }
                      },
                    }
                  : { role: 'img' })}
                x={LEFT + Math.floor(slot / 7) * (CELL + GAP)}
                y={TOP + (slot % 7) * (CELL + GAP)}
                width={CELL}
                height={CELL}
                rx={2.5}
                fill={SEQUENTIAL[heatBucket(day.count, max)]}
              >
                <title>{label}</title>
              </rect>
            )
          })}
        </svg>
      </div>
      <div className="flex items-center gap-1.5 self-end text-[11px] text-fg-faint" aria-hidden>
        Less
        {SEQUENTIAL.map((c) => (
          <span key={c} className="size-2.5 rounded-[2px]" style={{ background: c }} />
        ))}
        More
      </div>
    </div>
  )
}
