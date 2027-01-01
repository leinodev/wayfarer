import { describe, expect, it } from 'vitest'

import { clampDistance, DEFAULT_DISTANCE, detailLevel, layerOpacity, MAX_DISTANCE, MIN_DISTANCE } from './lod'

describe('level of detail by camera distance', () => {
  it('shows only the particle globe and its ring from far away', () => {
    expect(layerOpacity(MAX_DISTANCE)).toEqual({ particles: 1, ring: 1, coast: 0, borders: 0, labels: 0 })
  })

  it('shows the orbital ring around the whole globe and fades it out as soon as you zoom in', () => {
    expect(layerOpacity(DEFAULT_DISTANCE).ring).toBe(1)
    expect(layerOpacity(3.6).ring).toBe(0)
    // gone before the coastlines start to show, so it never crosses the map
    for (let d = 3.6; d >= MIN_DISTANCE; d -= 0.1) expect(layerOpacity(d).ring).toBe(0)
    expect(layerOpacity(3.4).coast).toBe(0)
  })

  it('brings in coastlines and continent names at mid zoom', () => {
    const mid = layerOpacity(3)
    expect(mid.coast).toBeGreaterThan(0.5)
    expect(mid.borders).toBe(0)
    expect(mid.labels).toBe(1)
  })

  it('shows country borders up close and dims the particles', () => {
    expect(layerOpacity(MIN_DISTANCE)).toEqual({ particles: 0.35, ring: 0, coast: 1, borders: 1, labels: 0 })
  })

  it('fades smoothly and monotonically', () => {
    let last = 0
    for (let d = MAX_DISTANCE; d >= MIN_DISTANCE; d -= 0.05) {
      const b = layerOpacity(d).borders
      expect(b).toBeGreaterThanOrEqual(last)
      last = b
    }
  })

  it('clamps zoom and switches to finer borders when close', () => {
    expect(clampDistance(0.5)).toBe(MIN_DISTANCE)
    expect(clampDistance(99)).toBe(MAX_DISTANCE)
    expect(clampDistance(DEFAULT_DISTANCE)).toBe(DEFAULT_DISTANCE)
    expect(detailLevel(MAX_DISTANCE)).toBe('110m')
    expect(detailLevel(2)).toBe('50m')
  })
})
