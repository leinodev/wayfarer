import { describe, expect, it } from 'vitest'

import { routeLegs, routePoints } from './route'

const MILAN = { name: 'Milan', lat: 45.46, lon: 9.19 }
const DUBAI = { name: 'Dubai', lat: 25.08, lon: 55.31 }
const DOHA = { name: 'Doha', lat: 25.29, lon: 51.53 }

describe('trip routes', () => {
  it('flies out from the departure and back to the final destination', () => {
    const legs = routeLegs({ departure: MILAN, stops: [DUBAI], destination: MILAN })
    expect(legs.map((l) => [l.from.name, l.to.name])).toEqual([
      ['Milan', 'Dubai'],
      ['Dubai', 'Milan'],
    ])
  })

  it('lifts a leg that retraces an earlier one, so the flight back stays visible', () => {
    const [out, back] = routeLegs({ departure: MILAN, stops: [DUBAI], destination: MILAN })
    expect(out.lift).toBe(1)
    expect(back.lift).toBeGreaterThan(1)
    expect(out.bend).toBe(0)
    expect(back.bend).toBeGreaterThan(0)
  })

  it('draws only the stops when there are no ends, and nothing for a single stop', () => {
    expect(routeLegs({ departure: null, stops: [MILAN, DUBAI], destination: null })).toHaveLength(1)
    expect(routeLegs({ departure: null, stops: [DUBAI], destination: null })).toEqual([])
  })

  it('skips a leg that goes nowhere', () => {
    const legs = routeLegs({ departure: DUBAI, stops: [DUBAI, DOHA], destination: null })
    expect(legs.map((l) => l.to.name)).toEqual(['Doha'])
  })

  it('marks every place once, ends included', () => {
    expect(routePoints({ departure: MILAN, stops: [DUBAI, DOHA], destination: MILAN }).map((p) => p.name)).toEqual(['Milan', 'Dubai', 'Doha'])
  })
})
