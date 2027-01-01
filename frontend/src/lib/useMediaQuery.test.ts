import { act, renderHook } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { mobileViewport, resetViewport } from '@/test/viewport'

import { useIsMobile, useMediaQuery } from './useMediaQuery'

describe('useMediaQuery', () => {
  it('answers the query and follows changes', () => {
    const { result } = renderHook(() => useMediaQuery('(max-width: 639px)'))
    expect(result.current).toBe(false)
    act(() => mobileViewport())
    expect(result.current).toBe(true)
    act(() => resetViewport())
    expect(result.current).toBe(false)
  })

  it('useIsMobile is true on a phone-width screen', () => {
    mobileViewport()
    const { result } = renderHook(() => useIsMobile())
    expect(result.current).toBe(true)
  })
})
