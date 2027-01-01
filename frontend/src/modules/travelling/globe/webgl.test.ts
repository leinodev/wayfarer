import { afterEach, describe, expect, it, vi } from 'vitest'

import { accentColor, canUseWebGL } from './webgl'

afterEach(() => {
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
  document.documentElement.style.removeProperty('--color-green-400')
})

describe('WebGL detection', () => {
  it('says no in a browser without WebGL', () => {
    expect(canUseWebGL()).toBe(false)
  })

  it('says yes when a context can be made, and no when making one throws', () => {
    vi.stubGlobal('WebGLRenderingContext', function WebGLRenderingContext() {})
    const spy = vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({} as never)
    expect(canUseWebGL()).toBe(true)
    spy.mockReturnValue(null)
    expect(canUseWebGL()).toBe(false)
    spy.mockImplementation(() => {
      throw new Error('blocked')
    })
    expect(canUseWebGL()).toBe(false)
  })

  it("reads the accent from the theme, with the app's green as fallback", () => {
    expect(accentColor()).toBe('#5adba0')
    document.documentElement.style.setProperty('--color-green-400', '#123456')
    expect(accentColor()).toBe('#123456')
  })
})
