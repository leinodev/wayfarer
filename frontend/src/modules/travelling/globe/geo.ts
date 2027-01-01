/** Sphere maths for the globe. y is up; longitude 0 faces +z (towards the default camera). */

export type LatLon = { lat: number; lon: number }
export type Vec3 = [number, number, number]

const RAD = Math.PI / 180

export function latLonToVec3(lat: number, lon: number, radius = 1): Vec3 {
  const phi = lat * RAD
  const lambda = lon * RAD
  return [radius * Math.cos(phi) * Math.sin(lambda), radius * Math.sin(phi), radius * Math.cos(phi) * Math.cos(lambda)]
}

export function vec3ToLatLon([x, y, z]: Vec3 | number[]): LatLon {
  const r = Math.hypot(x, y, z) || 1
  return { lat: Math.asin(Math.max(-1, Math.min(1, y / r))) / RAD, lon: Math.atan2(x, z) / RAD }
}

function unit(p: LatLon): Vec3 {
  return latLonToVec3(p.lat, p.lon, 1)
}

const dot = (a: Vec3, b: Vec3) => a[0] * b[0] + a[1] * b[1] + a[2] * b[2]

/** Angle between two points seen from the centre, in radians. */
export function centralAngle(a: LatLon, b: LatLon): number {
  return Math.acos(Math.max(-1, Math.min(1, dot(unit(a), unit(b)))))
}

/** `n + 1` points along the shorter great circle from `a` to `b` (slerp). */
export function greatCircle(a: LatLon, b: LatLon, n: number): LatLon[] {
  const pa = unit(a)
  const pb = unit(b)
  const omega = centralAngle(a, b)
  if (omega < 1e-9) return Array.from({ length: n + 1 }, () => ({ ...a }))
  if (Math.PI - omega < 1e-6) {
    // Antipodes: any great circle works; go via a point 90° away so slerp stays defined.
    const helper: Vec3 = Math.abs(pa[1]) < 0.9 ? [0, 1, 0] : [1, 0, 0]
    const d = dot(helper, pa)
    const mid: Vec3 = [helper[0] - d * pa[0], helper[1] - d * pa[1], helper[2] - d * pa[2]]
    const len = Math.hypot(...mid)
    const m = vec3ToLatLon([mid[0] / len, mid[1] / len, mid[2] / len])
    const half = Math.ceil(n / 2)
    return [...greatCircle(a, m, half), ...greatCircle(m, b, n - half).slice(1)]
  }
  const sin = Math.sin(omega)
  return Array.from({ length: n + 1 }, (_, i) => {
    const t = i / n
    const wa = Math.sin((1 - t) * omega) / sin
    const wb = Math.sin(t * omega) / sin
    return vec3ToLatLon([wa * pa[0] + wb * pb[0], wa * pa[1] + wb * pb[1], wa * pa[2] + wb * pb[2]])
  })
}

/** How high (in globe radii) an arc of this central angle rises at its middle. */
export function arcLift(angle: number): number {
  return 0.04 + 0.25 * (angle / Math.PI)
}

/**
 * Points of a trip leg: the great circle lifted off the surface, highest in the middle.
 * `scale` raises the arc; `bend` pushes its middle sideways, along a × b, which points the other way
 * for the reverse leg, so a flight back runs beside the flight out instead of on top of it.
 */
export function arcPoints(a: LatLon, b: LatLon, radius: number, n: number, scale = 1, bend = 0): Vec3[] {
  const lift = arcLift(centralAngle(a, b)) * scale
  const [ax, ay, az] = latLonToVec3(a.lat, a.lon)
  const [bx, by, bz] = latLonToVec3(b.lat, b.lon)
  const normal: Vec3 = [ay * bz - az * by, az * bx - ax * bz, ax * by - ay * bx]
  const size = Math.hypot(...normal) || 1
  return greatCircle(a, b, n).map((p, i) => {
    const wave = Math.sin((Math.PI * i) / n)
    const [x, y, z] = latLonToVec3(p.lat, p.lon)
    const side = (bend * wave) / size
    const moved: Vec3 = [x + normal[0] * side, y + normal[1] * side, z + normal[2] * side]
    const r = (radius * (1 + lift * wave)) / Math.hypot(...moved)
    return [moved[0] * r, moved[1] * r, moved[2] * r]
  })
}
