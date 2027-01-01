/**
 * The three.js globe. The only file that imports three; GlobePanel loads it lazily. Map data is
 * bundled (Natural Earth via world-atlas) and fetched from our own origin: no tile servers.
 */
import * as THREE from 'three'
import { OrbitControls } from 'three/addons/controls/OrbitControls.js'
import type { Topology } from 'topojson-specification'
import countries110Url from 'world-atlas/countries-110m.json?url'
import land110Url from 'world-atlas/land-110m.json?url'

import { meshSegments } from './borders'
import { CONTINENTS } from './continents'
import { arcPoints, latLonToVec3, vec3ToLatLon } from './geo'
import { routeLegs, routePoints } from './route'
import type { GlobeController, GlobeData, GlobeOptions } from './GlobePanel'
import { clampDistance, DEFAULT_DISTANCE, detailLevel, layerOpacity, MAX_DISTANCE, MIN_DISTANCE } from './lod'
import { buildRingGeometry, buildSphereGeometry, particleMaterial } from './particles'

const RAD = Math.PI / 180
const GOAL_COLOR = '#fbbf24'
const BG = '#05070d'

async function loadTopology(url: string): Promise<Topology> {
  const res = await fetch(url)
  if (!res.ok) throw new Error(`map data ${res.status}`)
  return (await res.json()) as Topology
}

function disposeTree(object: THREE.Object3D) {
  object.traverse((child) => {
    const mesh = child as THREE.Mesh
    mesh.geometry?.dispose()
    const material = mesh.material as THREE.Material | THREE.Material[] | undefined
    if (Array.isArray(material)) material.forEach((m) => m.dispose())
    else material?.dispose()
  })
}

export async function createGlobe(container: HTMLElement, options: GlobeOptions): Promise<GlobeController> {
  const pixelRatio = Math.min(window.devicePixelRatio || 1, 1.6)
  const renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true })
  renderer.setClearColor(0x000000, 0)
  renderer.setPixelRatio(pixelRatio)
  renderer.outputColorSpace = THREE.SRGBColorSpace
  const canvas = renderer.domElement
  canvas.style.cssText = 'position:absolute;inset:0;width:100%;height:100%;display:block;touch-action:none'
  canvas.setAttribute('aria-hidden', 'true')
  container.appendChild(canvas)

  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(38, 1, 0.01, 100)
  camera.position.set(0, 0.6, DEFAULT_DISTANCE)
  camera.lookAt(0, 0, 0)

  // Occluder: hides the far side of arcs and borders, keeps the particle shell readable.
  const occluder = new THREE.Mesh(new THREE.SphereGeometry(0.93, 64, 48), new THREE.MeshBasicMaterial({ color: BG }))
  scene.add(occluder)
  const pickSphere = new THREE.Mesh(new THREE.SphereGeometry(1, 48, 32), new THREE.MeshBasicMaterial({ visible: false }))
  scene.add(pickSphere)

  const sphereMaterial = particleMaterial(options.accent, 16, pixelRatio)
  const sphere = new THREE.Points(buildSphereGeometry(6500), sphereMaterial)
  scene.add(sphere)
  const ringMaterial = particleMaterial(options.accent, 14, pixelRatio)
  const ring = new THREE.Points(buildRingGeometry(1700), ringMaterial)
  ring.rotation.set(-0.42, 0, 0.22) // the skill's tilt: the ring reads as orbital, not flat
  scene.add(ring)

  const coastMaterial = new THREE.LineBasicMaterial({ color: '#cbd5e1', transparent: true, opacity: 0, depthWrite: false })
  const bordersMaterial = new THREE.LineBasicMaterial({ color: options.accent, transparent: true, opacity: 0, depthWrite: false })
  const coast = new THREE.LineSegments(new THREE.BufferGeometry(), coastMaterial)
  const borders = new THREE.LineSegments(new THREE.BufferGeometry(), bordersMaterial)
  scene.add(coast, borders)
  let detail: '110m' | '50m' | 'loading' = '110m'
  let disposed = false

  const setOutlines = (countries: Topology, land: Topology) => {
    coast.geometry.dispose()
    borders.geometry.dispose()
    coast.geometry = new THREE.BufferGeometry().setAttribute(
      'position',
      new THREE.BufferAttribute(meshSegments(land, 'land', 'all', 1.002), 3),
    )
    borders.geometry = new THREE.BufferGeometry().setAttribute(
      'position',
      new THREE.BufferAttribute(meshSegments(countries, 'countries', 'interior', 1.003), 3),
    )
  }
  const [countries110, land110] = await Promise.all([loadTopology(countries110Url), loadTopology(land110Url)])
  setOutlines(countries110, land110)

  const loadFineOutlines = () => {
    detail = 'loading'
    Promise.all([
      import('world-atlas/countries-50m.json?url').then((m) => loadTopology(m.default)),
      import('world-atlas/land-50m.json?url').then((m) => loadTopology(m.default)),
    ]).then(
      ([countries, land]) => {
        if (disposed) return
        setOutlines(countries, land)
        detail = '50m'
      },
      () => {
        detail = '110m' // keep the coarse outlines; try again on the next zoom
      },
    )
  }

  // Continent names: HTML so they stay crisp; positioned every frame, hidden on the far side.
  const labelLayer = document.createElement('div')
  labelLayer.setAttribute('aria-hidden', 'true')
  labelLayer.style.cssText = 'position:absolute;inset:0;pointer-events:none;overflow:hidden'
  container.appendChild(labelLayer)
  const labels = CONTINENTS.map((c) => {
    const el = document.createElement('span')
    el.textContent = c.name
    el.style.cssText =
      'position:absolute;left:0;top:0;font:600 11px/1 system-ui,sans-serif;letter-spacing:.18em;text-transform:uppercase;color:#e2e8f0;white-space:nowrap;opacity:0;transition:opacity .2s'
    labelLayer.appendChild(el)
    return { el, at: new THREE.Vector3(...latLonToVec3(c.lat, c.lon, 1.04)) }
  })

  const tripsGroup = new THREE.Group()
  const goalsGroup = new THREE.Group()
  scene.add(tripsGroup, goalsGroup)
  const stopGeometry = new THREE.SphereGeometry(0.009, 12, 8)
  let data: GlobeData = { trips: [], goalPlaces: [], layer: 'trips', selectedId: null }
  let framed = false

  const buildData = () => {
    for (const group of [tripsGroup, goalsGroup]) {
      for (const child of [...group.children]) {
        group.remove(child)
        if (child instanceof THREE.Mesh && child.geometry === stopGeometry) {
          ;(child.material as THREE.Material).dispose()
        } else disposeTree(child)
      }
    }
    const anySelected = data.selectedId !== null
    const tripsDimmed = data.layer === 'goals'
    for (const trip of data.trips) {
      const selected = trip.id === data.selectedId
      const opacity = tripsDimmed ? 0.18 : anySelected && !selected ? 0.3 : 0.95
      const color = new THREE.Color(options.accent).lerp(new THREE.Color('#ffffff'), selected ? 0.45 : trip.status === 'upcoming' ? 0.25 : 0)
      for (const leg of routeLegs(trip)) {
        const points = arcPoints(leg.from, leg.to, 1.004, 64, leg.lift, leg.bend).map((p) => new THREE.Vector3(...p))
        const geometry = new THREE.BufferGeometry().setFromPoints(points)
        const material =
          trip.status === 'upcoming'
            ? new THREE.LineDashedMaterial({ color, transparent: true, opacity, dashSize: 0.025, gapSize: 0.018 })
            : new THREE.LineBasicMaterial({ color, transparent: true, opacity })
        const line = new THREE.Line(geometry, material)
        if (trip.status === 'upcoming') line.computeLineDistances()
        line.userData.tripId = trip.id
        tripsGroup.add(line)
      }
      for (const stop of routePoints(trip)) {
        const dot = new THREE.Mesh(stopGeometry, new THREE.MeshBasicMaterial({ color: selected ? '#ffffff' : color, transparent: true, opacity }))
        dot.position.set(...latLonToVec3(stop.lat, stop.lon, 1.004))
        dot.userData.tripId = trip.id
        dot.userData.baseScale = 1
        tripsGroup.add(dot)
      }
    }
    const goalsOpacity = data.layer === 'goals' ? 1 : 0.35
    for (const spot of data.goalPlaces) {
      const base = new THREE.Vector3(...latLonToVec3(spot.place.lat, spot.place.lon, 1.002))
      const top = base.clone().multiplyScalar(1 + 0.04 + 0.03 * Math.min(spot.goals, 8))
      const done = spot.completed > 0
      const material = new THREE.LineBasicMaterial({ color: done ? GOAL_COLOR : '#a8a29e', transparent: true, opacity: goalsOpacity * (done ? 1 : 0.7) })
      goalsGroup.add(new THREE.Line(new THREE.BufferGeometry().setFromPoints([base, top]), material))
      const cap = new THREE.Mesh(stopGeometry, new THREE.MeshBasicMaterial({ color: done ? GOAL_COLOR : '#d6d3d1', transparent: true, opacity: goalsOpacity }))
      cap.position.copy(top)
      cap.userData.baseScale = 0.8 + 0.25 * Math.min(spot.completed, 6)
      goalsGroup.add(cap)
    }
  }

  const controls = new OrbitControls(camera, canvas)
  controls.enablePan = false
  controls.enableDamping = true
  controls.dampingFactor = 0.08
  controls.minDistance = MIN_DISTANCE
  controls.maxDistance = MAX_DISTANCE
  controls.zoomSpeed = 0.8
  controls.autoRotate = !options.reducedMotion && !options.pickMode
  controls.autoRotateSpeed = 0.45
  controls.addEventListener('start', () => {
    controls.autoRotate = false
  })

  const lookFrom = (lat: number, lon: number, distance: number) => {
    camera.position.set(...latLonToVec3(lat, lon, distance))
    camera.lookAt(0, 0, 0)
    controls.update()
  }

  // Clicks (not drags) select a trip, or pick a point in pick mode.
  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2()
  let downAt: { x: number; y: number } | null = null
  const onDown = (e: PointerEvent) => {
    downAt = { x: e.clientX, y: e.clientY }
  }
  const onUp = (e: PointerEvent) => {
    if (!downAt || Math.hypot(e.clientX - downAt.x, e.clientY - downAt.y) > 5) return
    downAt = null
    const rect = canvas.getBoundingClientRect()
    pointer.set(((e.clientX - rect.left) / rect.width) * 2 - 1, -((e.clientY - rect.top) / rect.height) * 2 + 1)
    raycaster.setFromCamera(pointer, camera)
    if (options.pickMode) {
      const hit = raycaster.intersectObject(pickSphere)[0]
      if (hit) options.onPick?.(vec3ToLatLon([hit.point.x, hit.point.y, hit.point.z]))
      return
    }
    raycaster.params.Line = { threshold: 0.012 * camera.position.length() }
    const surface = raycaster.intersectObject(pickSphere)[0]?.distance ?? Infinity
    const hit = raycaster.intersectObjects(tripsGroup.children).find((h) => h.distance <= surface + 0.02)
    if (hit) options.onSelect?.(hit.object.userData.tripId as string)
  }
  canvas.addEventListener('pointerdown', onDown)
  canvas.addEventListener('pointerup', onUp)

  const resize = () => {
    const width = Math.max(1, container.clientWidth)
    const height = Math.max(1, container.clientHeight)
    renderer.setSize(width, height, false)
    camera.aspect = width / height
    camera.updateProjectionMatrix()
  }
  const observer = new ResizeObserver(resize)
  observer.observe(container)
  resize()

  let raf = 0
  const timer = new THREE.Timer()
  const projected = new THREE.Vector3()
  const toCamera = new THREE.Vector3()
  const frame = (now?: number) => {
    raf = requestAnimationFrame(frame)
    timer.update(now)
    if (document.hidden) return
    const distance = camera.position.length()
    controls.rotateSpeed = Math.max(0.08, Math.min(0.6, (0.45 * (distance - 1)) / (DEFAULT_DISTANCE - 1)))
    controls.update()

    const t = options.reducedMotion ? 0 : timer.getElapsed()
    sphereMaterial.uniforms.u_time.value = t
    ringMaterial.uniforms.u_time.value = t
    const lod = layerOpacity(distance)
    sphereMaterial.uniforms.u_opacity.value = lod.particles
    ringMaterial.uniforms.u_opacity.value = lod.ring
    ring.visible = lod.ring > 0.01
    coastMaterial.opacity = 0.55 * lod.coast
    bordersMaterial.opacity = 0.6 * lod.borders
    coast.visible = lod.coast > 0.01
    borders.visible = lod.borders > 0.01
    if (detail === '110m' && detailLevel(distance) === '50m') loadFineOutlines()

    // Markers keep about the same size on screen at every zoom.
    const markerScale = Math.max(0.12, (distance - 1) / (DEFAULT_DISTANCE - 1))
    for (const group of [tripsGroup, goalsGroup]) {
      for (const child of group.children) {
        if (typeof child.userData.baseScale === 'number') child.scale.setScalar(child.userData.baseScale * markerScale)
      }
    }

    const { width, height } = canvas.getBoundingClientRect()
    toCamera.copy(camera.position).normalize()
    for (const { el, at } of labels) {
      const facing = at.clone().normalize().dot(toCamera)
      const visible = lod.labels > 0.01 && facing > 0.25
      el.style.opacity = visible ? String(lod.labels * Math.min(1, (facing - 0.25) * 3)) : '0'
      if (!visible) continue
      projected.copy(at).project(camera)
      el.style.transform = `translate(-50%,-50%) translate(${((projected.x + 1) / 2) * width}px,${((1 - projected.y) / 2) * height}px)`
    }
    renderer.render(scene, camera)
  }
  raf = requestAnimationFrame(frame)

  return {
    setData(next) {
      data = next
      buildData()
      const first = next.trips.find((tr) => tr.id === next.selectedId) ?? next.trips[0]
      if (!framed && first?.stops[0]) {
        framed = true
        lookFrom(first.stops[0].lat, first.stops[0].lon, camera.position.length())
      }
    },
    zoomBy(factor) {
      camera.position.setLength(clampDistance(camera.position.length() * factor))
      controls.update()
    },
    rotateBy(degLon, degLat) {
      controls.autoRotate = false
      const s = new THREE.Spherical().setFromVector3(camera.position)
      s.theta += degLon * RAD
      s.phi = Math.max(0.15, Math.min(Math.PI - 0.15, s.phi - degLat * RAD))
      camera.position.setFromSpherical(s)
      camera.lookAt(0, 0, 0)
      controls.update()
    },
    reset() {
      controls.autoRotate = false
      const first = data.trips[0]?.stops[0]
      lookFrom(first?.lat ?? 20, first?.lon ?? 0, DEFAULT_DISTANCE)
    },
    dispose() {
      disposed = true
      cancelAnimationFrame(raf)
      observer.disconnect()
      canvas.removeEventListener('pointerdown', onDown)
      canvas.removeEventListener('pointerup', onUp)
      controls.dispose()
      timer.dispose()
      disposeTree(scene)
      stopGeometry.dispose()
      renderer.dispose()
      canvas.remove()
      labelLayer.remove()
    },
  }
}

