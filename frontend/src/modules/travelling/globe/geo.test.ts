import { describe, expect, it } from 'vitest'

import { arcLift, arcPoints, centralAngle, greatCircle, latLonToVec3, vec3ToLatLon } from './geo'

const close = (a: number, b: number, digits = 6) => expect(a).toBeCloseTo(b, digits)

describe('globe geometry', () => {
  it('puts lat/lon on a sphere with y up and lon 0 facing +z', () => {
    const [x, y, z] = latLonToVec3(0, 0, 2)
    close(x, 0)
    close(y, 0)
    close(z, 2)
    const north = latLonToVec3(90, 123)
    close(north[1], 1)
    const east = latLonToVec3(0, 90)
    close(east[0], 1)
  })

  it('round-trips points, including poles and the antimeridian', () => {
    for (const [lat, lon] of [
      [38.7, -9.1],
      [-33.9, 151.2],
      [0, 180],
      [0, -179.999],
      [89.9, 10],
    ]) {
      const back = vec3ToLatLon(latLonToVec3(lat, lon, 3))
      close(back.lat, lat, 4)
      close(Math.cos((back.lon * Math.PI) / 180), Math.cos((lon * Math.PI) / 180), 4)
    }
    expect(vec3ToLatLon(latLonToVec3(90, 0)).lat).toBeCloseTo(90)
  })

  it('measures central angles', () => {
    close(centralAngle({ lat: 0, lon: 0 }, { lat: 0, lon: 90 }), Math.PI / 2)
    close(centralAngle({ lat: 10, lon: 10 }, { lat: 10, lon: 10 }), 0)
  })

  it('walks the great circle between two points', () => {
    const path = greatCircle({ lat: 0, lon: 0 }, { lat: 0, lon: 90 }, 8)
    expect(path).toHaveLength(9)
    close(path[0].lon, 0)
    close(path[8].lon, 90)
    close(path[4].lat, 0)
    close(path[4].lon, 45)
    const meridian = greatCircle({ lat: 0, lon: 0 }, { lat: 90, lon: 0 }, 2)
    close(meridian[1].lat, 45)
  })

  it('stays finite for identical and antipodal points', () => {
    for (const path of [
      greatCircle({ lat: 10, lon: 20 }, { lat: 10, lon: 20 }, 4),
      greatCircle({ lat: 0, lon: 0 }, { lat: 0, lon: 180 }, 4),
    ]) {
      for (const p of path) expect(Number.isFinite(p.lat) && Number.isFinite(p.lon)).toBe(true)
    }
  })

  it('lifts longer arcs higher, and the middle of an arc the most', () => {
    expect(arcLift(0.1)).toBeLessThan(arcLift(1))
    expect(arcLift(1)).toBeLessThan(arcLift(Math.PI))
    const pts = arcPoints({ lat: 0, lon: 0 }, { lat: 0, lon: 90 }, 1, 16)
    expect(pts).toHaveLength(17)
    const radius = (p: number[]) => Math.hypot(p[0], p[1], p[2])
    close(radius(pts[0]), 1)
    close(radius(pts[16]), 1)
    expect(radius(pts[8])).toBeCloseTo(1 + arcLift(Math.PI / 2), 6)
  })

  it('bends an arc sideways on request, to the right of travel, so the way back runs beside the way out', () => {
    const a = { lat: 0, lon: 0 }
    const b = { lat: 0, lon: 90 }
    const mid = (pts: number[][]) => vec3ToLatLon(pts[8])
    expect(mid(arcPoints(a, b, 1, 16)).lat).toBeCloseTo(0)
    const out = mid(arcPoints(a, b, 1, 16, 1, 0.1)).lat
    const back = mid(arcPoints(b, a, 1, 16, 1, 0.1)).lat
    expect(Math.abs(out)).toBeGreaterThan(2)
    expect(Math.sign(out)).toBe(-Math.sign(back))
    // the ends stay where they are
    const pts = arcPoints(a, b, 1, 16, 1, 0.1)
    expect(vec3ToLatLon(pts[0]).lat).toBeCloseTo(0)
    expect(vec3ToLatLon(pts[16]).lon).toBeCloseTo(90)
  })
})
