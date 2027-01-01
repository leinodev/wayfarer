import { useState, type FormEvent } from 'react'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError, TextareaField, TextField } from '@/components/ui/Field'
import { useGoals } from '@/features/goals/api'
import { ModuleSlots } from '@/modules/ModuleSlots'
import { useModuleSavers } from '@/modules/useModuleSavers'

import { pathErrors, TRIP_KIND, useSaveTrip, type PlaceIn, type Trip, type TripIn } from './api'
import { PlaceField } from './PlaceField'
import { newStop, type StopDraft } from './stops'
import { StopsEditor } from './StopsEditor'

export function TripDialog({ open, trip, onClose }: { open: boolean; trip?: Trip; onClose: () => void }) {
  return (
    <Dialog open={open} onClose={onClose} title={trip ? 'Edit trip' : 'New trip'} size="lg">
      <TripForm trip={trip} onClose={onClose} />
    </Dialog>
  )
}

function draftsOf(trip?: Trip): StopDraft[] {
  if (!trip?.stops.length) return [newStop()]
  return trip.stops.map((s) => ({ ...newStop(s.place), arrive_on: s.arrive_on ?? '', depart_on: s.depart_on ?? '' }))
}

const samePlace = (a: PlaceIn | null | undefined, b: PlaceIn | null | undefined) =>
  !!a && !!b && a.name === b.name && a.lat === b.lat && a.lon === b.lon

function TripForm({ trip, onClose }: { trip?: Trip; onClose: () => void }) {
  const goals = useGoals({})
  const save = useSaveTrip()
  const { registerSave, afterSave } = useModuleSavers()
  const [title, setTitle] = useState(trip?.title ?? '')
  const [start, setStart] = useState(trip?.start_date ?? '')
  const [end, setEnd] = useState(trip?.end_date ?? '')
  const [notes, setNotes] = useState(trip?.notes ?? '')
  const [stops, setStops] = useState<StopDraft[]>(() => draftsOf(trip))
  const [departure, setDeparture] = useState<PlaceIn | null>(trip?.departure ?? null)
  const [destination, setDestination] = useState<PlaceIn | null>(trip?.destination ?? null)
  // A round trip unless the saved trip ends somewhere other than where it started.
  const [roundTrip, setRoundTrip] = useState(() => !trip?.departure || !trip.destination || samePlace(trip.departure, trip.destination))
  const [goalIds, setGoalIds] = useState<Set<string>>(() => new Set(trip?.goals.map((g) => g.id)))
  const [checked, setChecked] = useState<Record<string, string>>({})

  const serverErrors = pathErrors(save.error)
  const errors = { ...serverErrors, ...checked }
  const generalError = save.error && Object.keys(serverErrors).length === 0 ? errorMessage(save.error) : null

  const validate = () => {
    const out: Record<string, string> = {}
    if (!title.trim()) out.title = 'Give the trip a title'
    if (!start) out.start_date = 'When does it start?'
    if (!end) out.end_date = 'When does it end?'
    if (start && end && end < start) out.end_date = "The trip can't end before it starts"
    stops.forEach((s, i) => {
      if (!s.place) out[`stops.${i}.place`] = 'Choose a place'
    })
    return out
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const found = validate()
    setChecked(found)
    if (Object.keys(found).length) return
    const body: TripIn = {
      title: title.trim(),
      notes: notes.trim() || null,
      start_date: start,
      end_date: end,
      departure,
      destination: departure && roundTrip ? departure : destination,
      stops: stops.map((s) => ({ place: s.place!, arrive_on: s.arrive_on || null, depart_on: s.depart_on || null })),
      goal_ids: (goals.data ?? []).filter((g) => goalIds.has(g.id)).map((g) => g.id),
    }
    save.mutate({ id: trip?.id, body }, { onSuccess: (saved) => afterSave(saved.id, onClose) })
  }

  const toggleGoal = (id: string) =>
    setGoalIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-5">
      <FormError message={generalError} />
      <TextField label="Title" placeholder="e.g. Lisbon and Porto" value={title} error={errors.title} onChange={(e) => setTitle(e.target.value)} />
      <div className="grid grid-cols-2 gap-3">
        <TextField label="From" type="date" value={start} error={errors.start_date} onChange={(e) => setStart(e.target.value)} />
        <TextField label="To" type="date" value={end} error={errors.end_date} onChange={(e) => setEnd(e.target.value)} />
      </div>

      <PlaceField
        label="Departure"
        hint="Where the trip starts from, e.g. home. Optional."
        value={departure}
        onChange={setDeparture}
        error={errors['departure.name'] ?? errors.departure}
        clearable
      />

      <StopsEditor stops={stops} onChange={setStops} errors={errors} />

      <div className="flex flex-col gap-3">
        {departure && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={roundTrip} onChange={(e) => setRoundTrip(e.target.checked)} />
            Return to departure
          </label>
        )}
        {!(departure && roundTrip) && (
          <PlaceField
            label="Final destination"
            hint="Where the trip finally ends, if not at the last stop. Optional."
            value={destination}
            onChange={setDestination}
            error={errors['destination.name'] ?? errors.destination}
            clearable
          />
        )}
      </div>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-sm font-medium">Goals</legend>
        <p className="text-xs text-fg-muted">Which goals is this trip for?</p>
        {errors.goal_ids && <p className="text-xs text-red-300">{errors.goal_ids}</p>}
        {goals.data?.length === 0 && <p className="text-sm text-fg-muted">No goals yet.</p>}
        <div className="grid max-h-48 gap-1 overflow-auto sm:grid-cols-2">
          {goals.data?.map((g) => (
            <label key={g.id} className="flex items-center gap-2 text-sm">
              <input type="checkbox" checked={goalIds.has(g.id)} onChange={() => toggleGoal(g.id)} />
              <span className="truncate">{g.title}</span>
            </label>
          ))}
        </div>
      </fieldset>

      <ModuleSlots slot="EntityFormSection" kind={TRIP_KIND} entityId={trip?.id} registerSave={registerSave} />

      <TextareaField label="Notes" value={notes} error={errors.notes} onChange={(e) => setNotes(e.target.value)} />

      <div className="flex justify-end gap-2 border-t border-border pt-4">
        <Button variant="ghost" onClick={onClose}>
          Cancel
        </Button>
        <Button type="submit" loading={save.isPending}>
          {trip ? 'Save changes' : 'Create trip'}
        </Button>
      </div>
    </form>
  )
}
