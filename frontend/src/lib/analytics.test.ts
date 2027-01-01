import { afterEach, describe, expect, it, vi } from 'vitest'

import { configureAnalytics, resetAnalyticsForTests, track } from './analytics'

const CONFIG = { script_url: 'https://stats.example.com/script.js', website_id: '0f8e2a5c-1111-4222-8333-944455556666' }
const scripts = () => [...document.querySelectorAll<HTMLScriptElement>('script[data-website-id]')]

describe('analytics', () => {
  afterEach(() => {
    resetAnalyticsForTests()
    vi.unstubAllGlobals()
  })

  it('does nothing without a configuration (self-hosted)', () => {
    configureAnalytics(null)
    expect(scripts()).toHaveLength(0)
    expect(() => track('signup-requested')).not.toThrow()
  })

  it('adds the Umami script once, without automatic page tracking', () => {
    configureAnalytics(CONFIG)
    configureAnalytics(CONFIG)
    const [script] = scripts()
    expect(scripts()).toHaveLength(1)
    expect(script.src).toBe(CONFIG.script_url)
    expect(script.dataset.websiteId).toBe(CONFIG.website_id)
    expect(script.dataset.autoTrack).toBe('false')
    expect(script.defer).toBe(true)
  })

  it('sends named events once the script has loaded', () => {
    const umami = { track: vi.fn() }
    vi.stubGlobal('umami', umami)
    configureAnalytics(CONFIG)
    track('checkout-started')
    expect(umami.track).toHaveBeenCalledWith('checkout-started')
  })

  it('drops events quietly while the script is missing or blocked', () => {
    configureAnalytics(CONFIG)
    expect(() => track('signup-completed')).not.toThrow()
  })
})
