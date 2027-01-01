import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'

import type { SlotProps } from '@/modules/types'

import { saveGoalTravel, useGoalTravel, useTrips, type PlaceIn } from './api'
import { PlaceField } from './PlaceField'

type Draft = { place: PlaceIn | null; tripIds: Set<string> }

const same = (a: Draft, b: Draft) =>
  JSON.stringify(a.place) === JSON.stringify(b.place) &&
  a.tripIds.size === b.tripIds.size &&
  [...a.tripIds].every((id) => b.tripIds.has(id))

/** The goal dialog's Travel section: where the goal is to be done, and the trips it is bound to. */
export function GoalTravelFields({ goalId, registerSave }: SlotProps['GoalFormSection']) {
  const qc = useQueryClient()
  const trips = useTrips('all')
  const travel = useGoalTravel(goalId)
  const [draft, setDraft] = useState<Draft>({ place: null, tripIds: new Set() })
  const initial = useRef<Draft>({ place: null, tripIds: new Set() })
  const loaded = useRef(!goalId)

  // Start from what is saved (once), so the user's edits are never overwritten by a refetch.
  useEffect(() => {
    if (loaded.current || !travel.data) return
    loaded.current = true
    const saved: Draft = {
      place: travel.data.place
        ? {
            name: travel.data.place.name,
            country_code: travel.data.place.country_code,
            lat: travel.data.place.lat,
            lon: travel.data.place.lon,
            geoname_id: travel.data.place.geoname_id,
          }
        : null,
      tripIds: new Set(travel.data.trips.map((t) => t.id)),
    }
    initial.current = saved
    setDraft(saved)
  }, [travel.data])

  const latest = useRef(draft)
  const tripOrder = useRef<string[]>([])
  useEffect(() => {
    latest.current = draft
    tripOrder.current = (trips.data ?? []).map((t) => t.id)
  }, [draft, trips.data])

  useEffect(
    () =>
      registerSave(async (id) => {
        const now = latest.current
        if (same(now, initial.current)) return
        try {
          await saveGoalTravel(qc, id, {
            place: now.place,
            trip_ids: tripOrder.current.filter((t) => now.tripIds.has(t)),
          })
        } catch (err) {
          console.warn('travelling: goal travel not saved', { goalId: id })
          throw err
        }
      }),
    [registerSave, qc],
  )

  const toggle = (id: string) =>
    setDraft((d) => {
      const tripIds = new Set(d.tripIds)
      if (tripIds.has(id)) tripIds.delete(id)
      else tripIds.add(id)
      return { ...d, tripIds }
    })

  return (
    <fieldset className="flex flex-col gap-3 rounded-[10px] border border-border p-3">
      <legend className="px-1 text-sm font-medium">Travel</legend>
      <PlaceField
        label="Goal place"
        hint="Where this goal is to be done. The globe shows where you complete the most."
        value={draft.place}
        onChange={(place) => setDraft((d) => ({ ...d, place }))}
        clearable
      />
      {trips.data && trips.data.length > 0 && (
        <div className="flex flex-col gap-1">
          <p className="text-sm font-medium">Trips</p>
          <div className="grid max-h-40 gap-1 overflow-auto sm:grid-cols-2">
            {trips.data.map((t) => (
              <label key={t.id} className="flex items-center gap-2 text-sm">
                <input type="checkbox" checked={draft.tripIds.has(t.id)} onChange={() => toggle(t.id)} />
                <span className="truncate">{t.title}</span>
              </label>
            ))}
          </div>
        </div>
      )}
    </fieldset>
  )
}
