import { QueryClient } from '@tanstack/react-query'
import { describe, expect, it, vi } from 'vitest'

import { invalidateGoalViews } from './api'

function invalidations(structural: boolean) {
  const qc = new QueryClient()
  const spy = vi.spyOn(qc, 'invalidateQueries')
  invalidateGoalViews(qc, 'g1', { structural })
  return spy.mock.calls.map(([filters]) => filters)
}

describe('invalidateGoalViews', () => {
  it('refetches the graph when goals or links change', () => {
    const calls = invalidations(true)
    expect(calls).toContainEqual({ queryKey: ['graph'] })
    expect(calls).toContainEqual({ queryKey: ['goal'] })
  })

  it('refreshes the calendar after any goal or progress change', () => {
    expect(invalidations(true)).toContainEqual({ queryKey: ['calendar'] })
    expect(invalidations(false)).toContainEqual({ queryKey: ['calendar'] })
  })

  it('only marks the graph stale for progress changes, so nothing heavy refetches', () => {
    const calls = invalidations(false)
    expect(calls).toContainEqual({ queryKey: ['graph'], refetchType: 'none' })
    expect(calls).not.toContainEqual({ queryKey: ['graph'] })
    expect(calls).toContainEqual({ queryKey: ['goal'] })
  })
})
