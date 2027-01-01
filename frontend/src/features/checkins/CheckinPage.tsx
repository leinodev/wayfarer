import { eachDayOfInterval, endOfMonth, format, getISODay } from 'date-fns'
import { ChevronLeft, ChevronRight } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useToday } from '@/features/auth/api'
import { cn } from '@/lib/cn'
import { monthOf, monthRange, parseISODate, shiftMonth, toISODate } from '@/lib/dates'

import { useCheckins, type Checkin } from './api'
import { CheckinForm } from './CheckinForm'

const WEEKDAYS = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']

/** Productivity → cell colour on the red↔green scale (number is also shown, never colour alone). */
const productivityCell: Record<number, string> = {
  1: 'bg-red-800 text-red-300',
  2: 'bg-red-900 text-red-300',
  3: 'bg-surface-3 text-fg',
  4: 'bg-green-800 text-green-300',
  5: 'bg-green-600 text-bg',
}

function dayLabel(iso: string, checkin: Checkin | undefined): string {
  const day = format(parseISODate(iso), 'MMMM d')
  if (!checkin) return `${day}, no check-in`
  if (checkin.productivity) return `${day}, productivity ${checkin.productivity} of 5`
  return `${day}, checked in`
}

export function CheckinPage() {
  const today = useToday()
  const [month, setMonth] = useState(() => monthOf(today))
  const [selected, setSelected] = useState(today)
  const checkins = useCheckins(monthRange(month, today))
  const byDate = new Map((checkins.data ?? []).map((c) => [c.checkin_date, c]))

  const first = parseISODate(month)
  const days = eachDayOfInterval({ start: first, end: endOfMonth(first) }).map(toISODate)
  const leading = getISODay(first) - 1

  return (
    <section className="flex flex-col gap-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Check-in</h1>
        <p className="mt-1 text-sm text-fg-muted">
          A 15-second daily snapshot. It's what lets Wayfarer find what makes your days better.
        </p>
      </header>

      <div className="grid gap-6 lg:grid-cols-[22rem_1fr]">
        <Card className="flex flex-col gap-4 lg:order-last">
          <h2 className="text-lg font-semibold">{format(parseISODate(selected), 'EEEE, MMMM d')}</h2>
          <CheckinForm key={selected} date={selected} large />
        </Card>
        <Card className="flex flex-col gap-4 self-start">
          <div className="flex items-center justify-between">
            <Button variant="ghost" size="sm" aria-label="Previous month" onClick={() => setMonth(shiftMonth(month, -1))}>
              <ChevronLeft aria-hidden className="size-4" />
            </Button>
            <span className="text-sm font-medium">{format(first, 'MMMM yyyy')}</span>
            <Button
              variant="ghost"
              size="sm"
              aria-label="Next month"
              disabled={month === monthOf(today)}
              onClick={() => setMonth(shiftMonth(month, 1))}
            >
              <ChevronRight aria-hidden className="size-4" />
            </Button>
          </div>
          <div className="grid grid-cols-7 gap-1 text-center">
            {WEEKDAYS.map((d) => (
              <span key={d} aria-hidden className="pb-1 text-[11px] text-fg-faint">
                {d}
              </span>
            ))}
            {Array.from({ length: leading }, (_, i) => (
              <span key={`blank-${i}`} />
            ))}
            {days.map((iso) => {
              const checkin = byDate.get(iso)
              const future = iso > today
              return (
                <button
                  key={iso}
                  type="button"
                  disabled={future}
                  aria-pressed={iso === selected}
                  aria-label={dayLabel(iso, checkin)}
                  onClick={() => setSelected(iso)}
                  className={cn(
                    'relative aspect-square rounded-md text-xs tabular transition-colors disabled:cursor-not-allowed disabled:opacity-30',
                    checkin?.productivity
                      ? productivityCell[checkin.productivity]
                      : checkin
                        ? 'border border-green-800 text-fg'
                        : 'text-fg-muted hover:bg-surface-2',
                    iso === selected && 'ring-2 ring-fg/70',
                    iso === today && 'font-semibold',
                  )}
                >
                  {Number(iso.slice(8))}
                </button>
              )
            })}
          </div>
          <p className="text-[11px] text-fg-faint">Colour shows productivity: red low, green high.</p>
        </Card>

      </div>
    </section>
  )
}
