import { describe, expect, it } from 'vitest'

import { buildRingGeometry, buildSphereGeometry, globeParticleFragment, globeParticleVertex, particleMaterial } from './particles'

const radii = (g: ReturnType<typeof buildSphereGeometry>) => {
  const p = g.getAttribute('position')
  return Array.from({ length: p.count }, (_, i) => Math.hypot(p.getX(i), p.getY(i), p.getZ(i)))
}

describe('globe particles (globe-particles skill)', () => {
  it('builds a thin luminous shell around the unit sphere with a neutral core layer', () => {
    const g = buildSphereGeometry(500)
    expect(g.getAttribute('position').count).toBe(500)
    for (const r of radii(g)) expect(r).toBeGreaterThanOrEqual(0.94 - 1e-6)
    for (const r of radii(g)) expect(r).toBeLessThanOrEqual(1 + 1e-6)
    const layers = Array.from(g.getAttribute('a_layer').array)
    expect(Math.max(...layers)).toBeLessThan(0.28)
  })

  it('builds a separate, flattened accent ring outside the sphere', () => {
    const g = buildRingGeometry(400, 1.55, 0.09)
    const p = g.getAttribute('position')
    for (let i = 0; i < p.count; i++) {
      expect(Math.abs(p.getY(i))).toBeLessThanOrEqual(0.09 * 0.29 + 1e-6)
      expect(Math.hypot(p.getX(i), p.getZ(i))).toBeGreaterThan(1.5)
    }
    expect(Math.min(...Array.from(g.getAttribute('a_layer').array))).toBeGreaterThanOrEqual(0.72)
  })

  it('uses additive, depth-free circular points that can fade and never balloon', () => {
    const m = particleMaterial('#5adba0', 16, 2)
    expect(m.transparent).toBe(true)
    expect(m.depthWrite).toBe(false)
    expect(m.uniforms.u_opacity.value).toBe(1)
    expect(m.uniforms.u_pointSize.value).toBe(32)
    expect(m.uniforms.u_maxPointSize.value).toBe(11)
    expect(globeParticleVertex).toContain('min(u_maxPointSize')
    expect(globeParticleFragment).toContain('alpha * u_opacity')
    m.dispose()
  })
})
