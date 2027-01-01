/** Whether this browser can draw the globe. jsdom (tests) has no WebGL at all. */
export function canUseWebGL(): boolean {
  if (typeof window === 'undefined' || typeof window.WebGLRenderingContext === 'undefined') return false
  try {
    const canvas = document.createElement('canvas')
    return Boolean(canvas.getContext('webgl2') ?? canvas.getContext('webgl'))
  } catch {
    return false
  }
}

/** The app's primary colour (the globe's accent), from the theme rather than hard-coded. */
export function accentColor(): string {
  const value = getComputedStyle(document.documentElement).getPropertyValue('--color-green-400').trim()
  return value || '#5adba0'
}
