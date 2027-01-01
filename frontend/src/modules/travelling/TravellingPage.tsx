import { Pencil, Plane, Plus, Trash2 } from 'lucide-react'
import { useCallback, useEffect, useId, useState } from 'react'
import { useSearchParams } from 'react-router'

import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/Dialog'
import { SelectField } from '@/components/ui/Field'
import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { cn } from '@/lib/cn'
import { formatDate } from '@/lib/format'
import { ModuleSlots } from '@/modules/ModuleSlots'

import { routeLabel, TRIP_KIND, useDeleteTrip, useGlobe, useTrips, type Globe, type Trip } from './api'
import { GlobePanel, type GlobeLayer } from './globe/GlobePanel'
import { asPeriod, PERIODS, type Period } from './periods'
import { TripDialog } from './TripDialog'

const LAYERS = [
  { value: 'trips', label: 'Trips' },
  { value: 'goals', label: 'Goal places' },
] as const

const EMPTY: Globe = { trips: [], goal_places: [], top_places: [] }

export function TravellingPage() {
  const [params, setParams] = useSearchParams()
  const period = asPeriod(params.get('period'))
  const openTripId = params.get('trip')
  const [layer, setLayer] = useState<GlobeLayer>('trips')
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const [removing, setRemoving] = useState<Trip | null>(null)
  const trips = useTrips(period)
  const globe = useGlobe(period)
  const remove = useDeleteTrip()

  const setParam = (key: string, value: string | null) =>
    setParams((prev) => {
      const out = new URLSearchParams(prev)
      if (value) out.set(key, value)
      else out.delete(key)
      return out
    })
  const editing = openTripId ? trips.data?.find((t) => t.id === openTripId) : undefined
  const select = useCallback((id: string) => setSelectedId(id), [])

  useEffect(() => {
    if (!selectedId) return
    document.getElementById(`trip-${selectedId}`)?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' })
  }, [selectedId])

  const data = globe.data ?? EMPTY

  return (
    <section className="flex flex-col gap-5">
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">Travelling</h1>
          <p className="mt-1 text-sm text-fg-muted">Where you have been, where you are going, and where your goals get done.</p>
        </div>
        <Button onClick={() => setCreating(true)}>
          <Plus aria-hidden className="size-4" />
          New trip
        </Button>
      </header>

      <div className="flex flex-wrap items-end gap-4">
        <div className="w-48">
          <SelectField
            label="Period"
            value={period}
            onChange={(e) => setParam('period', e.target.value === 'all' ? null : e.target.value)}
          >
            {PERIODS.map((p) => (
              <option key={p.value} value={p.value}>
                {p.label}
              </option>
            ))}
          </SelectField>
        </div>
        <SegmentedControl name="travel-layer" legend="Show" options={[...LAYERS]} value={layer} onChange={setLayer} />
      </div>

      <GlobePanel trips={data.trips} goalPlaces={data.goal_places} layer={layer} selectedId={selectedId} onSelect={select} />

      <div className="grid gap-5 lg:grid-cols-[1fr_18rem]">
        <TripList
          trips={trips.data}
          loading={trips.isPending}
          period={period}
          selectedId={selectedId}
          onSelect={setSelectedId}
          onEdit={(t) => setParam('trip', t.id)}
          onRemove={setRemoving}
        />
        <TopPlaces data={data} />
      </div>

      <p className="text-xs text-fg-muted">Places: GeoNames (CC BY 4.0) · Borders: Natural Earth</p>

      <TripDialog open={creating} onClose={() => setCreating(false)} />
      {editing && <TripDialog key={editing.id} open trip={editing} onClose={() => setParam('trip', null)} />}
      <ConfirmDialog
        open={removing !== null}
        onClose={() => setRemoving(null)}
        onConfirm={() => removing && remove.mutate(removing.id, { onSuccess: () => setRemoving(null) })}
        title={`Delete ${removing?.title ?? 'trip'}?`}
        description="Its stops go too. Goals bound to it stay."
        pending={remove.isPending}
      />
    </section>
  )
}

function TripList({
  trips,
  loading,
  period,
  selectedId,
  onSelect,
  onEdit,
  onRemove,
}: {
  trips: Trip[] | undefined
  loading: boolean
  period: Period
  selectedId: string | null
  onSelect: (id: string) => void
  onEdit: (trip: Trip) => void
  onRemove: (trip: Trip) => void
}) {
  const id = useId()
  const label = PERIODS.find((p) => p.value === period)?.label ?? ''
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3 rounded-[10px] border border-border bg-surface p-4">
      <div className="flex items-baseline gap-2">
        <h2 id={id} className="text-sm font-semibold">
          Trips in this period
        </h2>
        <span className="text-xs text-fg-muted">{label}</span>
      </div>
      {loading ? null : !trips?.length ? (
        <p className="flex items-center gap-2 text-sm text-fg-muted">
          <Plane aria-hidden className="size-4" />
          No trips in this period
        </p>
      ) : (
        <ul className="flex flex-col divide-y divide-border">
          {trips.map((t) => (
            <li
              key={t.id}
              id={`trip-${t.id}`}
              aria-label={t.title}
              aria-current={selectedId === t.id ? 'true' : undefined}
              className={cn(
                'flex flex-wrap items-center gap-x-3 gap-y-1 py-2',
                selectedId === t.id && 'rounded-md bg-green-900/30 px-2',
              )}
            >
              <button type="button" onClick={() => onSelect(t.id)} className="min-w-0 flex-1 text-left">
                <span className="block truncate font-medium">{t.title}</span>
                <span className="block truncate text-sm text-fg-muted">{routeLabel(t)}</span>
              </button>
              <span className="text-sm tabular text-fg-muted">
                {formatDate(t.start_date)} – {formatDate(t.end_date)}
              </span>
              {t.status === 'upcoming' && <span className="rounded bg-sky-900/50 px-1.5 text-xs text-sky-300">Upcoming</span>}
              {t.goals.length > 0 && (
                <span className="text-xs text-fg-muted">
                  {t.goals.length} {t.goals.length === 1 ? 'goal' : 'goals'}
                </span>
              )}
              <div className="flex gap-1 empty:hidden">
                <ModuleSlots slot="EntityPanel" kind={TRIP_KIND} entityId={t.id} />
              </div>
              <div className="flex gap-1">
                <Button variant="ghost" size="sm" aria-label={`Edit ${t.title}`} onClick={() => onEdit(t)}>
                  <Pencil aria-hidden className="size-4" />
                </Button>
                <Button variant="ghost" size="sm" aria-label={`Delete ${t.title}`} onClick={() => onRemove(t)}>
                  <Trash2 aria-hidden className="size-4" />
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

function TopPlaces({ data }: { data: Globe }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3 rounded-[10px] border border-border bg-surface p-4">
      <h2 id={id} className="text-sm font-semibold">
        Most goals completed in
      </h2>
      {data.top_places.length === 0 ? (
        <p className="text-sm text-fg-muted">Give a goal a place (in the goal&apos;s dialog) to see where you get things done.</p>
      ) : (
        <ol className="flex flex-col gap-1 text-sm">
          {data.top_places.map((p) => (
            <li
              key={`${p.name}-${p.country_code}`}
              aria-label={`${p.name}${p.country_code ? `, ${p.country_code}` : ''}: ${p.completed} completed`}
              className="flex items-baseline gap-2"
            >
              <span className="truncate">{p.name}</span>
              <span className="text-xs text-fg-muted">{p.country_code}</span>
              <span className="ml-auto tabular font-semibold text-amber-300">{p.completed}</span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
