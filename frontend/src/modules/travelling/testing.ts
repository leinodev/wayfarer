/** Test data builders for the travelling module (used only by its tests). */
import type { Schemas } from '@/api/client'

let seq = 0
const id = () => `00000000-0000-4000-a000-${String(++seq).padStart(12, '0')}`

export const LISBON: Schemas['PlaceOut'] = { name: 'Lisbon', country_code: 'PT', lat: 38.71667, lon: -9.13333, geoname_id: 2267057 }
export const MILAN: Schemas['PlaceOut'] = { name: 'Milan', country_code: 'IT', lat: 45.46427, lon: 9.18951, geoname_id: 3173435 }
export const PORTO: Schemas['PlaceOut'] = { name: 'Porto', country_code: 'PT', lat: 41.14961, lon: -8.61099, geoname_id: 2735943 }

export function makeStop(over: Partial<Schemas['TrvStopOut']> = {}, position = 0): Schemas['TrvStopOut'] {
  return { id: id(), position, place: LISBON, arrive_on: null, depart_on: null, ...over }
}

export function makeTrip(over: Partial<Schemas['TrvTripOut']> = {}): Schemas['TrvTripOut'] {
  return {
    id: id(),
    title: 'Portugal',
    notes: null,
    start_date: '2026-05-03',
    end_date: '2026-05-09',
    status: 'past',
    departure: null,
    destination: null,
    stops: [makeStop({ place: LISBON }, 0), makeStop({ place: PORTO }, 1)],
    goals: [],
    created_at: '2026-04-01T10:00:00Z',
    updated_at: '2026-04-01T10:00:00Z',
    ...over,
  }
}

export function makePlaceHit(over: Partial<Schemas['PlaceHit']> = {}): Schemas['PlaceHit'] {
  return { geoname_id: 2267057, name: 'Lisbon', country_code: 'PT', country_name: 'Portugal', lat: 38.71667, lon: -9.13333, ...over }
}

export function globeOf(trips: Schemas['TrvTripOut'][], over: Partial<Schemas['TrvGlobeOut']> = {}): Schemas['TrvGlobeOut'] {
  return {
    trips: trips.map((t) => ({
      id: t.id,
      title: t.title,
      start_date: t.start_date,
      end_date: t.end_date,
      status: t.status,
      departure: t.departure ? { name: t.departure.name, lat: t.departure.lat, lon: t.departure.lon } : null,
      stops: t.stops.map((s) => ({ name: s.place.name, lat: s.place.lat, lon: s.place.lon })),
      destination: t.destination ? { name: t.destination.name, lat: t.destination.lat, lon: t.destination.lon } : null,
    })),
    goal_places: [],
    top_places: [],
    ...over,
  }
}
