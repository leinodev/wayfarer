import { describe, expect, it } from 'vitest'

import { routeLabel } from './api'

const place = (name: string) => ({ place: { name } })

describe('routeLabel', () => {
  it('names the stops in order', () => {
    expect(routeLabel({ departure: null, stops: [place('Lisbon'), place('Porto')], destination: null })).toBe('Lisbon → Porto')
  })

  it('starts at the departure and ends at the final destination', () => {
    expect(routeLabel({ departure: { name: 'Milan' }, stops: [place('Dubai')], destination: { name: 'Milan' } })).toBe('Milan → Dubai → Milan')
  })
})
