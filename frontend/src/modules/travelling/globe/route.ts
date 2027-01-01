/** A trip as the globe draws it: departure → stops → final destination. */

export type RoutePoint = { name: string; lat: number; lon: number }
export type RouteTrip = { departure?: RoutePoint | null; stops: RoutePoint[]; destination?: RoutePoint | null }
export type RouteLeg = { from: RoutePoint; to: RoutePoint; lift: number; bend: number }

const key = (p: RoutePoint) => `${p.lat.toFixed(3)},${p.lon.toFixed(3)}`

function path(trip: RouteTrip): RoutePoint[] {
  return [...(trip.departure ? [trip.departure] : []), ...trip.stops, ...(trip.destination ? [trip.destination] : [])]
}

/**
 * The legs between consecutive places. A leg that retraces an earlier one (the flight home on a
 * round trip) is lifted higher and bent aside, so the two arcs don't sit on top of each other.
 */
export function routeLegs(trip: RouteTrip): RouteLeg[] {
  const points = path(trip)
  const seen = new Map<string, number>()
  const legs: RouteLeg[] = []
  for (let i = 1; i < points.length; i++) {
    const from = points[i - 1]
    const to = points[i]
    if (key(from) === key(to)) continue
    const pair = [key(from), key(to)].sort().join('|')
    const repeats = seen.get(pair) ?? 0
    seen.set(pair, repeats + 1)
    legs.push({ from, to, lift: 1 + 0.6 * repeats, bend: 0.05 * repeats })
  }
  return legs
}

/** Every place on the route once, in the order first reached. */
export function routePoints(trip: RouteTrip): RoutePoint[] {
  const seen = new Set<string>()
  return path(trip).filter((p) => !seen.has(key(p)) && Boolean(seen.add(key(p))))
}
