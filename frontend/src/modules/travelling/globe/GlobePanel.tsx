import { Minus, Plus, RotateCcw } from 'lucide-react'
import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent } from 'react'

import { cn } from '@/lib/cn'

import type { GlobeTrip, GoalPlace } from '../api'
import type { LatLon } from './geo'
import { accentColor, canUseWebGL } from './webgl'

export type GlobeLayer = 'trips' | 'goals'
export type GlobeData = { trips: GlobeTrip[]; goalPlaces: GoalPlace[]; layer: GlobeLayer; selectedId: string | null }

/** What the panel needs from a drawn globe (GlobeView implements it with three.js). */
export type GlobeController = {
  setData: (data: GlobeData) => void
  zoomBy: (factor: number) => void
  rotateBy: (degLon: number, degLat: number) => void
  reset: () => void
  dispose: () => void
}

export type GlobeOptions = {
  accent: string
  reducedMotion: boolean
  pickMode?: boolean
  onSelect?: (tripId: string) => void
  onPick?: (point: LatLon) => void
}

export type GlobeFactory = (container: HTMLElement, options: GlobeOptions) => Promise<GlobeController>

// three.js and the border data load only when a globe is actually drawn.
const loadGlobe: GlobeFactory = async (container, options) => (await import('./GlobeView')).createGlobe(container, options)

const KEYS: Record<string, (c: GlobeController) => void> = {
  ArrowLeft: (c) => c.rotateBy(-10, 0),
  ArrowRight: (c) => c.rotateBy(10, 0),
  ArrowUp: (c) => c.rotateBy(0, 10),
  ArrowDown: (c) => c.rotateBy(0, -10),
  '+': (c) => c.zoomBy(0.8),
  '=': (c) => c.zoomBy(0.8),
  '-': (c) => c.zoomBy(1.25),
  '0': (c) => c.reset(),
}

export function GlobePanel({
  trips,
  goalPlaces,
  layer,
  selectedId = null,
  onSelect,
  pickMode = false,
  onPick,
  webgl,
  createGlobe = loadGlobe,
  className,
}: {
  trips: GlobeTrip[]
  goalPlaces: GoalPlace[]
  layer: GlobeLayer
  selectedId?: string | null
  onSelect?: (tripId: string) => void
  pickMode?: boolean
  onPick?: (point: LatLon) => void
  /** Overrides WebGL detection (tests). */
  webgl?: boolean
  createGlobe?: GlobeFactory
  className?: string
}) {
  const supported = useMemo(() => webgl ?? canUseWebGL(), [webgl])
  const [failed, setFailed] = useState(false)
  const helpId = useId()
  const container = useRef<HTMLDivElement>(null)
  const controller = useRef<GlobeController | null>(null)
  const data: GlobeData = useMemo(() => ({ trips, goalPlaces, layer, selectedId }), [trips, goalPlaces, layer, selectedId])
  const latest = useRef(data)
  // The globe is built once; callbacks are read from the props it was created with.
  const options = useRef({ onSelect, onPick, pickMode })

  useEffect(() => {
    if (!supported || !container.current) return
    let cancelled = false
    createGlobe(container.current, {
      accent: accentColor(),
      reducedMotion: window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false,
      ...options.current,
    }).then(
      (globe) => {
        if (cancelled) return globe.dispose()
        controller.current = globe
        globe.setData(latest.current)
      },
      () => {
        if (!cancelled) setFailed(true)
      },
    )
    return () => {
      cancelled = true
      controller.current?.dispose()
      controller.current = null
    }
  }, [supported, createGlobe])

  useEffect(() => {
    latest.current = data
    controller.current?.setData(data)
  }, [data])

  if (!supported || failed) {
    return (
      <p className="rounded-[10px] border border-border bg-surface p-4 text-sm text-fg-muted">
        The globe needs WebGL, which this browser doesn&apos;t offer. Your trips are listed below.
      </p>
    )
  }

  function drive(action: (c: GlobeController) => void) {
    const globe = controller.current
    if (globe) action(globe)
  }
  const onKey = (e: KeyboardEvent<HTMLDivElement>) => {
    const action = KEYS[e.key]
    if (!action) return
    e.preventDefault()
    drive(action)
  }

  return (
    <div className={cn('relative overflow-hidden rounded-[14px] border border-border bg-[#05070d]', className)}>
      <div
        ref={container}
        role="img"
        tabIndex={0}
        aria-label={`Globe showing ${trips.length} ${trips.length === 1 ? 'trip' : 'trips'}`}
        aria-describedby={helpId}
        onKeyDown={onKey}
        className={cn(
          'relative aspect-square max-h-[min(620px,70dvh)] w-full focus-visible:outline-2 focus-visible:outline-green-400 sm:aspect-[16/10]',
          pickMode ? 'cursor-crosshair' : 'cursor-grab active:cursor-grabbing',
        )}
      />
      <p id={helpId} className="sr-only">
        Drag or use the arrow keys to turn the globe; scroll, pinch or press plus and minus to zoom; press 0 to reset.
      </p>
      <div className="absolute right-3 bottom-3 flex flex-col gap-1.5">
        {[
          { label: 'Zoom in', Icon: Plus, action: (c: GlobeController) => c.zoomBy(0.8) },
          { label: 'Zoom out', Icon: Minus, action: (c: GlobeController) => c.zoomBy(1.25) },
          { label: 'Reset view', Icon: RotateCcw, action: (c: GlobeController) => c.reset() },
        ].map(({ label, Icon, action }) => (
          <button
            key={label}
            type="button"
            aria-label={label}
            title={label}
            onClick={() => drive(action)}
            className="grid size-9 place-items-center rounded-full border border-white/10 bg-black/50 text-fg-muted backdrop-blur hover:text-fg"
          >
            <Icon aria-hidden className="size-4" />
          </button>
        ))}
      </div>
    </div>
  )
}
