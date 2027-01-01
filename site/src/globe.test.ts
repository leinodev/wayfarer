import { describe, expect, it } from 'vitest'

import { buildGlobePoints } from './globe'

const OPTIONS = { sphereCount: 400, ringCount: 200, radius: 1.35, ringRadius: 2.05, ringThickness: 0.12, seed: 7 }

function point(positions: Float32Array, i: number) {
  return [positions[i * 3], positions[i * 3 + 1], positions[i * 3 + 2]] as const
}

describe('buildGlobePoints', () => {
  it('makes one position, size and layer per particle', () => {
    const { positions, sizes, layers } = buildGlobePoints(OPTIONS)
    expect(positions).toHaveLength(600 * 3)
    expect(sizes).toHaveLength(600)
    expect(layers).toHaveLength(600)
  })

  it('packs the core into a sphere, denser towards its surface', () => {
    const { positions, layers } = buildGlobePoints(OPTIONS)
    for (let i = 0; i < OPTIONS.sphereCount; i++) {
      const [x, y, z] = point(positions, i)
      const r = Math.hypot(x, y, z)
      expect(r).toBeLessThanOrEqual(OPTIONS.radius + 1e-6)
      expect(r).toBeGreaterThanOrEqual(OPTIONS.radius * 0.58 - 1e-6)
      expect(layers[i]).toBeLessThan(0.3)
    }
  })

  it('lays the ring flat around it, in its band', () => {
    const { positions, layers } = buildGlobePoints(OPTIONS)
    for (let i = OPTIONS.sphereCount; i < OPTIONS.sphereCount + OPTIONS.ringCount; i++) {
      const [x, y, z] = point(positions, i)
      expect(Math.abs(Math.hypot(x, z) - OPTIONS.ringRadius)).toBeLessThanOrEqual(OPTIONS.ringThickness / 2 + 1e-6)
      expect(Math.abs(y)).toBeLessThanOrEqual(OPTIONS.ringThickness * 0.29 + 1e-6)
      expect(layers[i]).toBeGreaterThanOrEqual(0.72)
    }
  })

  it('is the same for the same seed', () => {
    expect(buildGlobePoints(OPTIONS).positions).toEqual(buildGlobePoints(OPTIONS).positions)
    expect(buildGlobePoints({ ...OPTIONS, seed: 8 }).positions).not.toEqual(buildGlobePoints(OPTIONS).positions)
  })
})
