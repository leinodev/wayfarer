import { Crosshair, MapPin, X } from 'lucide-react'
import { useEffect, useId, useRef, useState, type KeyboardEvent } from 'react'

import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { controlClass, TextField } from '@/components/ui/Field'
import { cn } from '@/lib/cn'

import { placeLabel, usePlaceSearch, type PlaceHit, type PlaceIn } from './api'
import { GlobePanel } from './globe/GlobePanel'
import { canUseWebGL } from './globe/webgl'

function useDebounced<T>(value: T, ms: number): T {
  const [out, setOut] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setOut(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return out
}

function fromHit(hit: PlaceHit): PlaceIn {
  return { name: hit.name, country_code: hit.country_code, lat: hit.lat, lon: hit.lon, geoname_id: hit.geoname_id }
}

type Manual = { name: string; lat: string; lon: string }

function fromManual(m: Manual): PlaceIn | null {
  const lat = Number(m.lat)
  const lon = Number(m.lon)
  const ok = m.name.trim() && m.lat !== '' && m.lon !== '' && Math.abs(lat) <= 90 && Math.abs(lon) <= 180
  return ok ? { name: m.name.trim(), country_code: null, lat, lon, geoname_id: null } : null
}

/**
 * Choose a place from the bundled list (search runs on our server, offline), by coordinates, or by
 * clicking the globe. Typing over a chosen place clears it until a new one is picked.
 */
export function PlaceField({
  label,
  value,
  onChange,
  error,
  hint,
  clearable = false,
}: {
  label: string
  value: PlaceIn | null
  onChange: (place: PlaceIn | null) => void
  error?: string
  hint?: string
  clearable?: boolean
}) {
  const id = useId()
  const [text, setText] = useState(value ? placeLabel(value) : '')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [manual, setManual] = useState<Manual | null>(null)
  const [picking, setPicking] = useState(false)
  const query = useDebounced(text, 200)
  const search = usePlaceSearch(open && !value ? query : '')
  const hits = search.data ?? []
  const webgl = canUseWebGL()

  // Follow outside changes (prefill, reorder, clear) unless the user is typing coordinates.
  const manualRef = useRef(manual)
  useEffect(() => {
    manualRef.current = manual
  }, [manual])
  const shown = value ? placeLabel(value) : ''
  useEffect(() => {
    if (!manualRef.current) setText(shown)
  }, [shown])

  const choose = (hit: PlaceHit) => {
    onChange(fromHit(hit))
    setText(placeLabel(hit))
    setOpen(false)
  }
  const editManual = (next: Manual) => {
    setManual(next)
    onChange(fromManual(next))
  }
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'ArrowDown' && hits.length) {
      e.preventDefault()
      setOpen(true)
      setActive((i) => (i + 1) % hits.length)
    } else if (e.key === 'ArrowUp' && hits.length) {
      e.preventDefault()
      setActive((i) => (i - 1 + hits.length) % hits.length)
    } else if (e.key === 'Enter' && open && hits[active]) {
      e.preventDefault()
      choose(hits[active])
    } else if (e.key === 'Escape' && open) {
      e.stopPropagation()
      setOpen(false)
    }
  }
  const listId = `${id}-list`
  const showList = open && !value && query.trim().length >= 2

  return (
    <div className="flex flex-col gap-1.5">
      {manual ? (
        <div className="grid gap-2 sm:grid-cols-[1fr_7rem_7rem]">
          <TextField label="Place name" value={manual.name} onChange={(e) => editManual({ ...manual, name: e.target.value })} />
          <TextField
            label="Latitude"
            type="number"
            step="any"
            min={-90}
            max={90}
            value={manual.lat}
            onChange={(e) => editManual({ ...manual, lat: e.target.value })}
          />
          <TextField
            label="Longitude"
            type="number"
            step="any"
            min={-180}
            max={180}
            value={manual.lon}
            onChange={(e) => editManual({ ...manual, lon: e.target.value })}
          />
        </div>
      ) : (
        <div className="relative flex flex-col gap-1.5">
          <label htmlFor={id} className="text-sm font-medium">
            {label}
          </label>
          <div className="relative">
            <MapPin aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-muted" />
            <input
              id={id}
              role="combobox"
              aria-expanded={showList}
              aria-controls={listId}
              aria-autocomplete="list"
              aria-activedescendant={showList && hits[active] ? `${id}-opt-${active}` : undefined}
              aria-invalid={error ? true : undefined}
              aria-describedby={error ? `${id}-error` : hint ? `${id}-hint` : undefined}
              autoComplete="off"
              placeholder="Search cities"
              value={text}
              onChange={(e) => {
                setText(e.target.value)
                setOpen(true)
                setActive(0)
                if (value) onChange(null)
              }}
              onFocus={() => setOpen(true)}
              onBlur={() => setOpen(false)}
              onKeyDown={onKey}
              className={cn(controlClass, 'pl-9', clearable && value && 'pr-9')}
            />
            {clearable && value && (
              <button
                type="button"
                aria-label="Clear place"
                onClick={() => {
                  onChange(null)
                  setText('')
                }}
                className="absolute top-1/2 right-2 grid size-6 -translate-y-1/2 place-items-center rounded text-fg-muted hover:text-fg"
              >
                <X aria-hidden className="size-4" />
              </button>
            )}
          </div>
          {showList && (
            <ul
              id={listId}
              role="listbox"
              aria-label={`${label} suggestions`}
              className="absolute top-full z-20 mt-1 max-h-64 w-full overflow-auto rounded-[10px] border border-border bg-surface-2 py-1 shadow-xl"
            >
              {hits.map((hit, i) => (
                <li
                  key={hit.geoname_id}
                  id={`${id}-opt-${i}`}
                  role="option"
                  aria-selected={i === active}
                  aria-label={`${hit.name}, ${hit.country_name}`}
                  onMouseDown={(e) => e.preventDefault()}
                  onClick={() => choose(hit)}
                  className={cn('flex cursor-pointer gap-2 px-3 py-1.5 text-sm', i === active && 'bg-surface-3')}
                >
                  <span>{hit.name}</span>
                  <span className="text-fg-muted">{hit.country_name}</span>
                </li>
              ))}
              {search.isFetched && hits.length === 0 && <li className="px-3 py-1.5 text-sm text-fg-muted">No matching city</li>}
            </ul>
          )}
        </div>
      )}
      {hint && !error && (
        <p id={`${id}-hint`} className="text-xs text-fg-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="text-xs text-red-300">
          {error}
        </p>
      )}
      <div className="flex flex-wrap gap-1">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            if (manual) {
              setManual(null)
              onChange(null)
              setText('')
            } else {
              editManual({ name: value?.name ?? '', lat: value ? String(value.lat) : '', lon: value ? String(value.lon) : '' })
            }
          }}
        >
          {manual ? 'Search the list' : 'Enter coordinates'}
        </Button>
        {webgl && (
          <Button variant="ghost" size="sm" onClick={() => setPicking(true)}>
            <Crosshair aria-hidden className="size-4" />
            Pick on globe
          </Button>
        )}
      </div>
      {picking && (
        <Dialog open onClose={() => setPicking(false)} title="Pick a place on the globe" size="lg">
          <p className="mb-3 text-sm text-fg-muted">Zoom in and click where it is. You can name it afterwards.</p>
          <GlobePanel
            trips={[]}
            goalPlaces={[]}
            layer="trips"
            pickMode
            onPick={(p) => {
              setPicking(false)
              editManual({ name: manual?.name || value?.name || 'Pinned place', lat: p.lat.toFixed(5), lon: p.lon.toFixed(5) })
            }}
          />
        </Dialog>
      )}
    </div>
  )
}
