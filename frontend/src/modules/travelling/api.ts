import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { api, ApiError, type Schemas } from '@/api/client'

import type { Period } from './periods'

export type Trip = Schemas['TrvTripOut']
export type TripIn = Schemas['TrvTripIn']
export type TripUpdate = Schemas['TrvTripUpdate']
export type Place = Schemas['PlaceOut']
export type PlaceIn = Schemas['PlaceIn']
export type PlaceHit = Schemas['PlaceHit']
export type Globe = Schemas['TrvGlobeOut']
export type GlobeTrip = Schemas['TrvGlobeTripOut']
export type GoalPlace = Schemas['TrvGoalPlaceOut']
export type GoalTravel = Schemas['TrvGoalTravelOut']
export type GoalTravelIn = Schemas['TrvGoalTravelIn']

export const trvKeys = {
  all: ['module', 'travelling'] as const,
  trips: (p: Period) => ['module', 'travelling', 'trips', p] as const,
  globe: (p: Period) => ['module', 'travelling', 'globe', p] as const,
  places: (q: string) => ['module', 'travelling', 'places', q] as const,
  goal: (id: string) => ['module', 'travelling', 'goal', id] as const,
}

export function invalidateTravel(qc: QueryClient) {
  return qc.invalidateQueries({ queryKey: trvKeys.all })
}

export function useTrips(period: Period) {
  return useQuery({
    queryKey: trvKeys.trips(period),
    queryFn: () => api<Trip[]>(`/travelling/trips?window=${period}`),
    placeholderData: keepPreviousData,
  })
}

export function useGlobe(period: Period) {
  return useQuery({
    queryKey: trvKeys.globe(period),
    queryFn: () => api<Globe>(`/travelling/globe?window=${period}`),
    placeholderData: keepPreviousData,
  })
}

export function usePlaceSearch(query: string) {
  const q = query.trim()
  return useQuery({
    queryKey: trvKeys.places(q.toLowerCase()),
    queryFn: () => api<PlaceHit[]>(`/travelling/places?${new URLSearchParams({ q, limit: '8' })}`),
    enabled: q.length >= 2,
    staleTime: Infinity,
  })
}

export function useSaveTrip() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, body }: { id?: string; body: TripIn }) =>
      id
        ? api<Trip>(`/travelling/trips/${id}`, { method: 'PATCH', json: body satisfies TripUpdate })
        : api<Trip>('/travelling/trips', { method: 'POST', json: body }),
    onSuccess: () => invalidateTravel(qc),
  })
}

export function useDeleteTrip() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api<void>(`/travelling/trips/${id}`, { method: 'DELETE' }),
    onSuccess: () => invalidateTravel(qc),
  })
}

export function useGoalTravel(goalId: string | undefined) {
  return useQuery({
    queryKey: trvKeys.goal(goalId ?? ''),
    queryFn: () => api<GoalTravel>(`/travelling/goals/${goalId}`),
    enabled: Boolean(goalId),
  })
}

export async function saveGoalTravel(qc: QueryClient, goalId: string, body: GoalTravelIn) {
  const out = await api<GoalTravel>(`/travelling/goals/${goalId}`, { method: 'PUT', json: body })
  await invalidateTravel(qc)
  return out
}

/** 422 details keyed by their full path, e.g. "stops.0.arrive_on" (core's helper keeps only the last part). */
export function pathErrors(err: unknown): Record<string, string> {
  if (!(err instanceof ApiError) || err.status !== 422 || !Array.isArray(err.details)) return {}
  const out: Record<string, string> = {}
  for (const d of err.details as { loc: (string | number)[]; msg: string }[]) {
    out[d.loc.slice(1).join('.')] = d.msg
  }
  return out
}

export function placeLabel(place: { name: string; country_code?: string | null }) {
  return place.country_code ? `${place.name}, ${place.country_code}` : place.name
}

type Named = { name: string }

/** "Milan → Dubai → Milan": departure, stops, final destination. */
/** The entity kind other modules use for trips (core's EntityFormSection / EntityPanel slots). */
export const TRIP_KIND = 'travelling.trip'

export function routeLabel(trip: { departure?: Named | null; stops: { place: Named }[]; destination?: Named | null }) {
  const names = [trip.departure?.name, ...trip.stops.map((s) => s.place.name), trip.destination?.name]
  return names.filter(Boolean).join(' → ')
}
