import type { Topology } from 'topojson-specification'
import { describe, expect, it } from 'vitest'

import { meshSegments } from './borders'

// Two unit squares sharing the edge (0,0)-(0,1); arc 0 is that shared edge.
const topology = {
  type: 'Topology',
  arcs: [
    [
      [0, 0],
      [0, 1],
    ],
    [
      [0, 1],
      [-1, 1],
      [-1, 0],
      [0, 0],
    ],
    [
      [0, 0],
      [1, 0],
      [1, 1],
      [0, 1],
    ],
  ],
  objects: {
    countries: {
      type: 'GeometryCollection',
      geometries: [
        { type: 'Polygon', arcs: [[0, 1]] },
        { type: 'Polygon', arcs: [[2, -1]] },
      ],
    },
  },
} as unknown as Topology

describe('topology to line segments on the sphere', () => {
  it('draws a shared border once', () => {
    const segments = meshSegments(topology, 'countries', 'interior', 1)
    expect(segments).toBeInstanceOf(Float32Array)
    expect(segments).toHaveLength(6)
    // (lat 0, lon 0) -> (lat 1, lon 0): y grows, x stays 0.
    expect(segments[0]).toBeCloseTo(0)
    expect(segments[2]).toBeCloseTo(1)
    expect(segments[4]).toBeGreaterThan(0)
  })

  it('draws every outline for coastlines', () => {
    expect(meshSegments(topology, 'countries', 'all', 1)).toHaveLength(7 * 6)
  })

  it('splits long segments so they follow the surface', () => {
    const long = {
      ...topology,
      arcs: [
        [
          [0, 0],
          [40, 0],
        ],
      ],
      objects: { land: { type: 'GeometryCollection', geometries: [{ type: 'LineString', arcs: [0] }] } },
    } as unknown as Topology
    const segments = meshSegments(long, 'land', 'all', 2)
    expect(segments.length / 6).toBeGreaterThanOrEqual(20)
    for (let i = 0; i < segments.length; i += 3) {
      expect(Math.hypot(segments[i], segments[i + 1], segments[i + 2])).toBeCloseTo(2, 5)
    }
  })
})
