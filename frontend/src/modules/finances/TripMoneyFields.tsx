import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'

import type { SlotProps } from '@/modules/types'

import { finKeys, saveTripItems, TRIP_KIND, useFinanceItems, useTripMoney } from './api'
import { signedMoney } from './money'

const same = (a: Set<string>, b: Set<string>) => a.size === b.size && [...a].every((id) => b.has(id))

/** The trip dialog's "Money" section: which incomes and expenses belong to the trip. */
export function TripMoneyFields({ kind, entityId, registerSave }: SlotProps['EntityFormSection']) {
  if (kind !== TRIP_KIND) return null
  return <Fields tripId={entityId} registerSave={registerSave} />
}

function Fields({ tripId, registerSave }: { tripId?: string; registerSave: SlotProps['EntityFormSection']['registerSave'] }) {
  const qc = useQueryClient()
  const all = useFinanceItems({})
  const items = { data: useMemo(() => all.data?.filter((i) => !i.archived), [all.data]) }
  const money = useTripMoney(tripId)
  const [chosen, setChosen] = useState<Set<string>>(new Set())
  const initial = useRef<Set<string>>(new Set())
  const loaded = useRef(!tripId)

  // Start from what is saved (once), so a refetch never overwrites the user's ticks.
  useEffect(() => {
    if (loaded.current || !money.data) return
    loaded.current = true
    const saved = new Set(money.data.items.map((i) => i.id))
    initial.current = saved
    setChosen(saved)
  }, [money.data])

  const latest = useRef(chosen)
  const order = useRef<string[]>([])
  useEffect(() => {
    latest.current = chosen
    order.current = (items.data ?? []).map((i) => i.id)
  }, [chosen, items.data])

  useEffect(
    () =>
      registerSave(async (id) => {
        const now = latest.current
        if (same(now, initial.current)) {
          // The trip itself was saved (maybe with new dates), so its totals may have moved.
          await qc.invalidateQueries({ queryKey: finKeys.tripMoney(id) })
          return
        }
        // Listed items first, in list order; keep links to items not listed (e.g. archived).
        const listed = order.current.filter((i) => now.has(i))
        const unlisted = [...now].filter((i) => !order.current.includes(i))
        try {
          await saveTripItems(qc, id, [...listed, ...unlisted])
        } catch (err) {
          console.warn('finances: trip money not saved', { tripId: id })
          throw err
        }
      }),
    [registerSave, qc],
  )

  const toggle = (id: string) =>
    setChosen((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })

  return (
    <fieldset className="flex flex-col gap-2">
      <legend className="mb-1 text-sm font-medium">Money</legend>
      <p className="text-xs text-fg-muted">Incomes and expenses of this trip.</p>
      {items.data?.length === 0 && <p className="text-sm text-fg-muted">No incomes or expenses yet.</p>}
      <div className="grid max-h-48 gap-1 overflow-auto sm:grid-cols-2">
        {items.data?.map((i) => (
          <label key={i.id} className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={chosen.has(i.id)} onChange={() => toggle(i.id)} />
            <span className="truncate">{i.title}</span>
            <span aria-hidden className={i.kind === 'income' ? 'ml-auto tabular text-green-300' : 'ml-auto tabular text-red-300'}>
              {signedMoney(i.amount, i.currency, i.kind)}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
