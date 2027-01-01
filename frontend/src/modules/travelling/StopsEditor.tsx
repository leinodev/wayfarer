import { ArrowDown, ArrowUp, Plus, Trash2 } from 'lucide-react'

import { Button } from '@/components/ui/Button'
import { TextField } from '@/components/ui/Field'

import { PlaceField } from './PlaceField'
import { newStop, type StopDraft } from './stops'

const MAX_STOPS = 30

/** Ordered stops of a trip. `errors` is keyed by path ("stops.0.arrive_on", "stops.1.place"). */
export function StopsEditor({
  stops,
  onChange,
  errors,
}: {
  stops: StopDraft[]
  onChange: (stops: StopDraft[]) => void
  errors: Record<string, string>
}) {
  const update = (i: number, patch: Partial<StopDraft>) => onChange(stops.map((s, j) => (j === i ? { ...s, ...patch } : s)))
  const move = (i: number, by: -1 | 1) => {
    const next = stops.slice()
    ;[next[i], next[i + by]] = [next[i + by], next[i]]
    onChange(next)
  }
  const placeError = (i: number) =>
    errors[`stops.${i}.place`] ??
    Object.entries(errors).find(([path]) => path.startsWith(`stops.${i}.place.`))?.[1]

  return (
    <fieldset className="flex flex-col gap-3">
      <legend className="mb-2 text-sm font-medium">Route</legend>
      {errors.stops && <p className="text-xs text-red-300">{errors.stops}</p>}
      <ol aria-label="Stops" className="flex flex-col gap-3">
        {stops.map((stop, i) => {
          const n = i + 1
          return (
            <li key={stop.key} aria-label={`Stop ${n}`} className="flex gap-3 rounded-[10px] border border-border bg-surface-2/40 p-3">
              <span aria-hidden className="mt-8 grid size-6 shrink-0 place-items-center rounded-full bg-green-900 text-xs font-semibold text-green-300">
                {n}
              </span>
              <div className="flex min-w-0 flex-1 flex-col gap-2">
                <PlaceField label="Place" value={stop.place} onChange={(place) => update(i, { place })} error={placeError(i)} />
                <div className="grid grid-cols-2 gap-2">
                  <TextField
                    label="Arrive"
                    type="date"
                    value={stop.arrive_on}
                    error={errors[`stops.${i}.arrive_on`]}
                    onChange={(e) => update(i, { arrive_on: e.target.value })}
                  />
                  <TextField
                    label="Leave"
                    type="date"
                    value={stop.depart_on}
                    error={errors[`stops.${i}.depart_on`]}
                    onChange={(e) => update(i, { depart_on: e.target.value })}
                  />
                </div>
              </div>
              <div className="flex flex-col gap-1">
                <Button variant="ghost" size="sm" aria-label={`Move stop ${n} up`} disabled={i === 0} onClick={() => move(i, -1)}>
                  <ArrowUp aria-hidden className="size-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Move stop ${n} down`}
                  disabled={i === stops.length - 1}
                  onClick={() => move(i, 1)}
                >
                  <ArrowDown aria-hidden className="size-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="sm"
                  aria-label={`Remove stop ${n}`}
                  disabled={stops.length === 1}
                  onClick={() => onChange(stops.filter((_, j) => j !== i))}
                >
                  <Trash2 aria-hidden className="size-4" />
                </Button>
              </div>
            </li>
          )
        })}
      </ol>
      <Button variant="secondary" size="sm" className="self-start" disabled={stops.length >= MAX_STOPS} onClick={() => onChange([...stops, newStop()])}>
        <Plus aria-hidden className="size-4" />
        Add stop
      </Button>
    </fieldset>
  )
}
