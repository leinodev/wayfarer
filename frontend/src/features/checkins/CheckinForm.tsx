import { useState } from 'react'

import { controlClass, FormError } from '@/components/ui/Field'
import { Rating } from '@/components/ui/Rating'
import { Spinner } from '@/components/ui/Spinner'
import { cn } from '@/lib/cn'

import { emptyCheckin, useCheckin, useSaveCheckin, type Checkin, type CheckinBody } from './api'

type RatingKey = 'mood' | 'energy' | 'stress' | 'productivity'

const RATINGS: { key: RatingKey; label: string; low: string; high: string; tone: 'positive' | 'negative' }[] = [
  { key: 'mood', label: 'Mood', low: 'Low', high: 'Great', tone: 'positive' },
  { key: 'energy', label: 'Energy', low: 'Drained', high: 'Charged', tone: 'positive' },
  { key: 'stress', label: 'Stress', low: 'Calm', high: 'Overwhelmed', tone: 'negative' },
  { key: 'productivity', label: 'Productivity', low: 'Stuck', high: 'Flowing', tone: 'positive' },
]

function bodyOf(c: Checkin | null): CheckinBody {
  const { checkin_date: _ignored, ...fields } = c ?? { checkin_date: '', ...emptyCheckin() }
  return fields
}

const sameBody = (a: CheckinBody, b: CheckinBody) => JSON.stringify(a) === JSON.stringify(b)

/** Daily check-in. Ratings save on click; sleep and note save when you leave the field. */
export function CheckinForm({
  date,
  compact = false,
  large = false,
}: {
  date: string
  compact?: boolean
  /** 44 px rating chips, for thumbs. */
  large?: boolean
}) {
  const checkin = useCheckin(date)
  if (checkin.isPending) return <Spinner />
  return <CheckinFields key={date} date={date} saved={checkin.data ?? null} compact={compact} large={large} />
}

function CheckinFields({
  date,
  saved,
  compact,
  large,
}: {
  date: string
  saved: Checkin | null
  compact: boolean
  large: boolean
}) {
  const save = useSaveCheckin(date)
  const current = bodyOf(saved)
  const [sleep, setSleep] = useState(current.sleep_hours == null ? '' : String(current.sleep_hours))
  const [note, setNote] = useState(current.note ?? '')
  const [sleepError, setSleepError] = useState<string>()

  const commit = (patch: Partial<CheckinBody>) => {
    const next = { ...current, ...patch }
    if (sameBody(next, current) || Object.values(next).every((v) => v == null)) return
    save.mutate(next)
  }

  const commitSleep = () => {
    if (sleep.trim() === '') return commit({ sleep_hours: null })
    const hours = Number(sleep)
    if (Number.isNaN(hours) || hours < 0 || hours > 24) return setSleepError('Use 0 to 24 hours')
    setSleepError(undefined)
    commit({ sleep_hours: Math.round(hours * 10) / 10 })
  }

  return (
    <div className="flex flex-col gap-4">
      {save.isError && <FormError message="Couldn't save your check-in. Please try again." />}
      <div className={cn('grid gap-4', compact ? 'sm:grid-cols-2 lg:grid-cols-4' : 'sm:grid-cols-2')}>
        {RATINGS.map((r) => (
          <Rating
            key={r.key}
            label={r.label}
            value={current[r.key] ?? null}
            onChange={(v) => commit({ [r.key]: v })}
            tone={r.tone}
            lowLabel={r.low}
            highLabel={r.high}
            size={large ? 'lg' : 'md'}
          />
        ))}
      </div>
      <div className={cn('grid gap-4', !compact && 'sm:grid-cols-[10rem_1fr]')}>
        <div className="flex flex-col gap-1.5">
          <label htmlFor={`${date}-sleep`} className="text-sm font-medium">
            Sleep (hours)
          </label>
          <input
            id={`${date}-sleep`}
            type="number"
            inputMode="decimal"
            min={0}
            max={24}
            step={0.5}
            value={sleep}
            aria-invalid={sleepError ? true : undefined}
            onChange={(e) => setSleep(e.target.value)}
            onBlur={commitSleep}
            className={cn(controlClass, 'w-32')}
          />
          {sleepError && <p className="text-xs text-red-300">{sleepError}</p>}
        </div>
        {!compact && (
          <div className="flex flex-col gap-1.5">
            <label htmlFor={`${date}-note`} className="text-sm font-medium">
              Note
            </label>
            <textarea
              id={`${date}-note`}
              rows={2}
              value={note}
              placeholder="Anything that shaped the day?"
              onChange={(e) => setNote(e.target.value)}
              onBlur={() => commit({ note: note.trim() || null })}
              className={cn(controlClass, 'h-auto py-2')}
            />
          </div>
        )}
      </div>
      <span role="status" className="h-4 text-xs text-fg-muted">
        {save.isPending ? 'Saving…' : save.isSuccess ? 'Saved' : ''}
      </span>
    </div>
  )
}
