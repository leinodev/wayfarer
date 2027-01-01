/** What the globe shows at each camera distance (in globe radii): far = particles, near = borders. */

export const MIN_DISTANCE = 1.25
export const MAX_DISTANCE = 6
export const DEFAULT_DISTANCE = 4.2

export type LayerOpacity = { particles: number; ring: number; coast: number; borders: number; labels: number }

/** 0 at `edge0`, 1 at `edge1`, smooth in between (edges may run either way). */
function smoothstep(edge0: number, edge1: number, x: number): number {
  const t = Math.max(0, Math.min(1, (x - edge0) / (edge1 - edge0)))
  return t * t * (3 - 2 * t)
}

export function layerOpacity(distance: number): LayerOpacity {
  const borders = smoothstep(2.6, 2.1, distance)
  return {
    particles: Math.round((1 - 0.65 * borders) * 1000) / 1000,
    // Full around the whole globe, gone once you zoom in, before the map starts to show.
    ring: smoothstep(3.6, 4.1, distance),
    coast: smoothstep(3.4, 2.8, distance),
    borders,
    labels: Math.min(smoothstep(4.2, 3.6, distance), smoothstep(1.8, 2.2, distance)),
  }
}

export function clampDistance(distance: number): number {
  return Math.max(MIN_DISTANCE, Math.min(MAX_DISTANCE, distance))
}

/** Natural Earth resolution worth drawing at this distance. */
export function detailLevel(distance: number): '110m' | '50m' {
  return distance < 2.2 ? '50m' : '110m'
}
