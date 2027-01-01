/** TopoJSON outlines as line segments on the sphere, ready for a THREE.LineSegments buffer. */
import { mesh } from 'topojson-client'
import type { Topology } from 'topojson-specification'

import { centralAngle, greatCircle, latLonToVec3, type LatLon } from './geo'

const MAX_STEP = (2 * Math.PI) / 180 // longer segments are split so they hug the surface

/**
 * `interior` draws each border shared by two features once (country borders);
 * `all` draws every outline (coastlines from the land object).
 */
export function meshSegments(topology: Topology, object: string, which: 'interior' | 'all', radius: number): Float32Array {
  const geometry = topology.objects[object]
  const lines =
    which === 'interior' ? mesh(topology, geometry as never, (a, b) => a !== b) : mesh(topology, geometry as never)
  const out: number[] = []
  for (const line of lines.coordinates) {
    for (let i = 1; i < line.length; i++) {
      const a: LatLon = { lon: line[i - 1][0], lat: line[i - 1][1] }
      const b: LatLon = { lon: line[i][0], lat: line[i][1] }
      const steps = Math.max(1, Math.ceil(centralAngle(a, b) / MAX_STEP))
      const path = steps === 1 ? [a, b] : greatCircle(a, b, steps)
      for (let j = 1; j < path.length; j++) {
        out.push(...latLonToVec3(path[j - 1].lat, path[j - 1].lon, radius), ...latLonToVec3(path[j].lat, path[j].lon, radius))
      }
    }
  }
  return new Float32Array(out)
}
