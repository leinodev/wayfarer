/**
 * The landing page's globe: a dense particle sphere with a tilted orbital ring (see the
 * globe-particles skill). The geometry is a pure, seeded function so it can be tested; the
 * renderer is set up only where WebGL exists, and stays still under reduced motion.
 */
import {
  AdditiveBlending,
  BufferAttribute,
  BufferGeometry,
  Color,
  PerspectiveCamera,
  Points,
  Scene,
  ShaderMaterial,
  SRGBColorSpace,
  WebGLRenderer,
} from 'three'

export interface GlobeOptions {
  sphereCount: number
  ringCount: number
  radius: number
  ringRadius: number
  ringThickness: number
  seed: number
}

export interface GlobePoints {
  positions: Float32Array
  sizes: Float32Array
  layers: Float32Array
}

/** mulberry32: small, fast, good enough for scattering points. */
function random(seed: number): () => number {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function buildGlobePoints(o: GlobeOptions): GlobePoints {
  const rand = random(o.seed)
  const total = o.sphereCount + o.ringCount
  const positions = new Float32Array(total * 3)
  const sizes = new Float32Array(total)
  const layers = new Float32Array(total)

  for (let i = 0; i < o.sphereCount; i++) {
    const z = rand() * 2 - 1
    const theta = rand() * Math.PI * 2
    // Biased towards the surface so the silhouette reads as a globe, not a cloud.
    const r = o.radius * (0.58 + Math.pow(rand(), 0.42) * 0.42)
    const root = Math.sqrt(1 - z * z)
    positions.set([Math.cos(theta) * root * r, Math.sin(theta) * root * r, z * r], i * 3)
    sizes[i] = 0.72 + rand() * 0.72
    layers[i] = rand() * 0.28
  }

  for (let j = 0; j < o.ringCount; j++) {
    const i = o.sphereCount + j
    const angle = rand() * Math.PI * 2
    const r = o.ringRadius + (rand() - 0.5) * o.ringThickness
    const y = (rand() - 0.5) * o.ringThickness * 0.58
    positions.set([Math.cos(angle) * r, y, Math.sin(angle) * r], i * 3)
    sizes[i] = 0.62 + rand() * 0.58
    layers[i] = 0.72 + rand() * 0.28
  }
  return { positions, sizes, layers }
}

const VERTEX = /* glsl */ `
attribute float a_size;
attribute float a_layer;
uniform float u_time;
uniform float u_pointSize;
varying float v_layer;
varying float v_depth;
varying float v_falloff;
void main() {
  vec3 pos = position * (1.0 + sin(u_time * 0.65 + a_layer * 4.0) * 0.012);
  vec4 mv = modelViewMatrix * vec4(pos, 1.0);
  gl_PointSize = u_pointSize * a_size * (1.0 / max(0.18, -mv.z));
  gl_Position = projectionMatrix * mv;
  v_layer = a_layer;
  v_depth = smoothstep(-1.8, 1.8, pos.z);
  v_falloff = smoothstep(2.45, 0.25, length(pos));
}`

const FRAGMENT = /* glsl */ `
precision highp float;
uniform vec3 u_coreColor;
uniform vec3 u_accentColor;
varying float v_layer;
varying float v_depth;
varying float v_falloff;
void main() {
  float d = length(gl_PointCoord - 0.5);
  float alpha = smoothstep(0.5, 0.0, d);
  alpha *= alpha;
  vec3 color = mix(u_coreColor, u_accentColor, smoothstep(0.35, 1.0, v_layer));
  color += vec3(1.0) * v_depth * 0.08;
  float lit = clamp(v_falloff + v_layer * 0.28, 0.0, 1.0);
  color = mix(color * 0.42, color, lit);
  alpha *= mix(0.52, 1.0, clamp(v_falloff + v_layer * 0.24, 0.0, 1.0));
  gl_FragColor = vec4(color, alpha);
}`

const TILT_X = -0.42
const TILT_Z = 0.22

/** Starts the globe on a canvas; returns a cleanup function, or null without WebGL. */
export function startGlobe(canvas: HTMLCanvasElement, accent: string): (() => void) | null {
  let renderer: WebGLRenderer
  try {
    renderer = new WebGLRenderer({ canvas, antialias: true, alpha: true })
  } catch {
    return null
  }
  renderer.setClearColor(0x000000, 0)
  renderer.outputColorSpace = SRGBColorSpace

  const scene = new Scene()
  const camera = new PerspectiveCamera(38, 1, 0.1, 100)
  // Far enough back that the ring (radius 2.05, tilted) fits inside a square canvas.
  camera.position.set(0, 0, 7.2)

  const small = window.matchMedia('(max-width: 640px)').matches
  const points = buildGlobePoints({
    sphereCount: small ? 1400 : 2600,
    ringCount: small ? 700 : 1300,
    radius: 1.35,
    ringRadius: 2.05,
    ringThickness: 0.12,
    seed: 2026,
  })
  const geometry = new BufferGeometry()
  geometry.setAttribute('position', new BufferAttribute(points.positions, 3))
  geometry.setAttribute('a_size', new BufferAttribute(points.sizes, 1))
  geometry.setAttribute('a_layer', new BufferAttribute(points.layers, 1))
  const material = new ShaderMaterial({
    vertexShader: VERTEX,
    fragmentShader: FRAGMENT,
    transparent: true,
    depthWrite: false,
    blending: AdditiveBlending,
    uniforms: {
      u_time: { value: 0 },
      u_pointSize: { value: 22 },
      u_coreColor: { value: new Color('#e3ece7') },
      u_accentColor: { value: new Color(accent) },
    },
  })
  const globe = new Points(geometry, material)
  globe.rotation.set(TILT_X, 0.6, TILT_Z)
  scene.add(globe)

  const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const pointer = { x: 0, y: 0 }
  let frame = 0

  function resize() {
    const w = Math.max(1, canvas.clientWidth)
    const h = Math.max(1, canvas.clientHeight)
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 1.6))
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
  }

  function render(time = 0) {
    const t = time / 1000
    material.uniforms.u_time.value = still ? 0 : t
    if (!still) {
      globe.rotation.y = 0.6 + t * 0.12
      globe.rotation.x = TILT_X + pointer.y * 0.08
      globe.rotation.z = TILT_Z + pointer.x * 0.08
      globe.scale.setScalar(1 + Math.sin(t * 0.55) * 0.045)
    }
    renderer.render(scene, camera)
    if (!still) frame = requestAnimationFrame(render)
  }

  function onResize() {
    cancelAnimationFrame(frame)
    resize()
    render(performance.now())
  }
  function onPointer(e: PointerEvent) {
    pointer.x = (e.clientX / window.innerWidth - 0.5) * 2
    pointer.y = (e.clientY / window.innerHeight - 0.5) * 2
  }

  resize()
  render()
  canvas.dataset.state = still ? 'still' : 'moving'
  window.addEventListener('resize', onResize)
  if (!still) window.addEventListener('pointermove', onPointer, { passive: true })

  return () => {
    cancelAnimationFrame(frame)
    window.removeEventListener('resize', onResize)
    window.removeEventListener('pointermove', onPointer)
    geometry.dispose()
    material.dispose()
    renderer.dispose()
  }
}
