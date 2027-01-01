import { act, renderHook } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { useModuleSavers } from './useModuleSavers'

describe('useModuleSavers', () => {
  it('calls done at once when no module registered a saver', () => {
    const { result } = renderHook(() => useModuleSavers())
    const done = vi.fn()
    result.current.afterSave('e1', done)
    expect(done).toHaveBeenCalledTimes(1)
  })

  it("runs every saver with the saved entity's id, then done, even if one fails", async () => {
    const { result } = renderHook(() => useModuleSavers())
    const seen: string[] = []
    act(() => {
      result.current.registerSave(async (id) => {
        seen.push(id)
      })
      result.current.registerSave(async () => {
        throw new Error('module failed')
      })
    })
    const done = vi.fn()
    result.current.afterSave('e1', done)
    expect(done).not.toHaveBeenCalled()
    await vi.waitFor(() => expect(done).toHaveBeenCalledTimes(1))
    expect(seen).toEqual(['e1'])
  })

  it('forgets a saver once it unregisters', () => {
    const { result } = renderHook(() => useModuleSavers())
    const save = vi.fn(async () => {})
    let unregister = () => {}
    act(() => {
      unregister = result.current.registerSave(save)
    })
    unregister()
    const done = vi.fn()
    result.current.afterSave('e1', done)
    expect(done).toHaveBeenCalledTimes(1)
    expect(save).not.toHaveBeenCalled()
  })
})
