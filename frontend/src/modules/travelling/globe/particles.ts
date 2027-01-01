/**
 * Particle globe, after the globe-particles skill: a dense white-hot sphere of points plus a thinner
 * tilted orbital ring in the accent colour. Two additions for an interactive map: `u_opacity` (so
 * zoom levels can fade a population) and a point-size cap (points don't balloon up close).
 */
import * as THREE from 'three'

export const globeParticleVertex = `
attribute float a_size;
attribute float a_layer;

uniform float u_time;
uniform float u_pointSize;
uniform float u_maxPointSize;

varying float v_layer;
varying float v_depth;
varying float v_falloff;

void main() {
  vec3 pos = position;
  float breathe = 1.0 + sin(u_time * 0.65 + a_layer * 4.0) * 0.012;
  pos *= breathe;

  vec4 mvPosition = modelViewMatrix * vec4(pos, 1.0);
  gl_PointSize = min(u_maxPointSize, u_pointSize * a_size * (1.0 / max(0.18, -mvPosition.z)));
  gl_Position = projectionMatrix * mvPosition;

  v_layer = a_layer;
  v_depth = smoothstep(-1.8, 1.8, pos.z);
  v_falloff = smoothstep(2.45, 0.25, length(pos));
}
`

export const globeParticleFragment = `
precision highp float;

uniform vec3 u_coreColor;
uniform vec3 u_accentColor;
uniform float u_opacity;

varying float v_layer;
varying float v_depth;
varying float v_falloff;

void main() {
  vec2 uv = gl_PointCoord - 0.5;
  float d = length(uv);
  float alpha = smoothstep(0.5, 0.0, d);
  alpha *= alpha;

  vec3 color = mix(u_coreColor, u_accentColor, smoothstep(0.35, 1.0, v_layer));
  color += vec3(1.0) * v_depth * 0.08;
  color = mix(color * 0.42, color, clamp(v_falloff + v_layer * 0.28, 0.0, 1.0));
  alpha *= mix(0.52, 1.0, clamp(v_falloff + v_layer * 0.24, 0.0, 1.0));

  gl_FragColor = vec4(color, alpha * u_opacity);
}
`

/** Points on a thin shell of the unit sphere (so arcs and borders sit on a readable surface). */
export function buildSphereGeometry(count: number, radius = 1, shell = 0.06): THREE.BufferGeometry {
  const positions = new Float32Array(count * 3)
  const sizes = new Float32Array(count)
  const layers = new Float32Array(count)
  for (let i = 0; i < count; i++) {
    const z = Math.random() * 2 - 1
    const theta = Math.random() * Math.PI * 2
    const r = radius * (1 - shell + Math.pow(Math.random(), 0.42) * shell)
    const root = Math.sqrt(1 - z * z)
    positions.set([Math.cos(theta) * root * r, Math.sin(theta) * root * r, z * r], i * 3)
    sizes[i] = 0.72 + Math.random() * 0.72
    layers[i] = Math.random() * 0.28
  }
  return withAttributes(positions, sizes, layers)
}

/** The orbital ring: a flattened band of accent points around the sphere. */
export function buildRingGeometry(count: number, ringRadius = 1.55, thickness = 0.09): THREE.BufferGeometry {
  const positions = new Float32Array(count * 3)
  const sizes = new Float32Array(count)
  const layers = new Float32Array(count)
  for (let i = 0; i < count; i++) {
    const angle = Math.random() * Math.PI * 2
    const r = ringRadius + (Math.random() - 0.5) * thickness
    const y = (Math.random() - 0.5) * thickness * 0.58
    positions.set([Math.cos(angle) * r, y, Math.sin(angle) * r], i * 3)
    sizes[i] = 0.62 + Math.random() * 0.58
    layers[i] = 0.72 + Math.random() * 0.28
  }
  return withAttributes(positions, sizes, layers)
}

function withAttributes(positions: Float32Array, sizes: Float32Array, layers: Float32Array) {
  const geometry = new THREE.BufferGeometry()
  geometry.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geometry.setAttribute('a_size', new THREE.BufferAttribute(sizes, 1))
  geometry.setAttribute('a_layer', new THREE.BufferAttribute(layers, 1))
  return geometry
}

export function particleMaterial(accent: string, pointSize: number, pixelRatio: number): THREE.ShaderMaterial {
  return new THREE.ShaderMaterial({
    vertexShader: globeParticleVertex,
    fragmentShader: globeParticleFragment,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    uniforms: {
      u_time: { value: 0 },
      u_pointSize: { value: pointSize * pixelRatio },
      u_maxPointSize: { value: 5.5 * pixelRatio },
      u_coreColor: { value: new THREE.Color(0xf8fafc) },
      u_accentColor: { value: new THREE.Color(accent) },
      u_opacity: { value: 1 },
    },
  })
}
