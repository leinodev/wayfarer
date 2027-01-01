import { Landmark, Plus, Trash2 } from 'lucide-react'
import { useId, useState } from 'react'

import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/Dialog'
import { EmptyState } from '@/components/ui/EmptyState'
import { Spinner } from '@/components/ui/Spinner'

import { useAsset, useAssets, useAssetTypes, useDeleteAsset, useNetWorth, type FinAsset, type FinNetWorth } from './api'
import { AssetDialog } from './AssetDialog'
import { formatMoney } from './money'

const signed = (n: number, currency: string) => `${n < 0 ? '−' : '+'}${formatMoney(Math.abs(n), currency)}`

/**
 * What the user owns and owes. Values here feed net worth only: they are never part of the
 * income and expense views.
 */
export function AssetsTab({ openAssetId, onOpenAsset }: { openAssetId?: string | null; onOpenAsset?: (id: string | null) => void }) {
  const [showArchived, setShowArchived] = useState(false)
  const [creating, setCreating] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [deleting, setDeleting] = useState<FinAsset | null>(null)
  const assets = useAssets({ archived: showArchived })
  const netWorth = useNetWorth()
  const types = useAssetTypes()
  const remove = useDeleteAsset()
  const label = (a: FinAsset) => types.data?.find((t) => t.type === a.type)?.label ?? a.type
  const base = netWorth.data?.base_currency ?? 'EUR'

  const openId = openAssetId ?? editingId
  // A linked asset (?asset=) may be archived and so not listed: fetch it on its own.
  const listed = assets.data?.find((a) => a.id === openId)
  const direct = useAsset(listed ? undefined : (openId ?? undefined))
  const editing = listed ?? direct.data
  const open = (id: string | null) => (onOpenAsset ? onOpenAsset(id) : setEditingId(id))

  return (
    <div className="flex flex-col gap-4">
      {netWorth.data && <NetWorthSummary data={netWorth.data} />}
      <div className="flex flex-wrap items-center gap-3">
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={showArchived} onChange={(e) => setShowArchived(e.target.checked)} className="accent-green-500" />
          Show archived
        </label>
        <Button className="ml-auto" onClick={() => setCreating(true)}>
          <Plus aria-hidden className="size-4" />
          New asset
        </Button>
      </div>

      {assets.isPending ? (
        <Spinner />
      ) : assets.isError ? (
        <EmptyState icon={Landmark} title="Couldn't load your assets" description="Please try again in a moment." />
      ) : assets.data.length === 0 ? (
        <EmptyState
          icon={Landmark}
          title="No assets yet"
          description="Add accounts, property, shares or loans. Incomes and expenses can then say which one they come from."
        />
      ) : (
        <>
          <AssetList title="Assets" assets={assets.data.filter((a) => !a.liability)} base={base} label={label} onOpen={open} onDelete={setDeleting} />
          <AssetList title="Liabilities" assets={assets.data.filter((a) => a.liability)} base={base} label={label} onOpen={open} onDelete={setDeleting} />
        </>
      )}

      <AssetDialog open={creating} onClose={() => setCreating(false)} />
      {editing && <AssetDialog key={editing.id} open asset={editing} onClose={() => open(null)} />}
      <ConfirmDialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={() => deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })}
        title={`Delete ${deleting?.name ?? 'asset'}?`}
        description="Its value history goes too. Incomes and expenses it generated stay, without the asset."
        pending={remove.isPending}
      />
    </div>
  )
}

function NetWorthSummary({ data }: { data: FinNetWorth }) {
  const id = useId()
  const base = data.base_currency
  const stats = [
    { label: 'Assets', value: formatMoney(data.assets, base) },
    { label: 'Liabilities', value: formatMoney(data.liabilities, base) },
    { label: 'Net worth', value: formatMoney(data.net, base) },
  ]
  return (
    <section aria-labelledby={id} className="flex flex-col gap-3 rounded-[10px] border border-border bg-surface p-4">
      <div className="flex flex-wrap items-baseline gap-x-3">
        <h2 id={id} className="text-sm font-semibold">
          Net worth
        </h2>
        <p className="text-xs text-fg-muted">What you own minus what you owe. Not counted in your incomes and expenses.</p>
      </div>
      <dl className="grid grid-cols-3 gap-3">
        {stats.map((s) => (
          <div key={s.label}>
            <dt className="text-xs text-fg-muted">{s.label}</dt>
            <dd className="tabular text-lg font-semibold">{s.value}</dd>
          </div>
        ))}
      </dl>
      {(data.unvalued > 0 || data.warnings.length > 0) && (
        <p className="flex flex-wrap gap-x-4 text-xs text-fg-muted">
          {data.unvalued > 0 && <span>{`${data.unvalued} without a value`}</span>}
          {data.warnings.length > 0 && <span className="text-amber-300">{`${data.warnings.length} left out: no exchange rate yet`}</span>}
        </p>
      )}
      <Sparkline points={data.history} />
    </section>
  )
}

/** Net worth at each month end, as a plain line; the figures above carry the exact amounts. */
function Sparkline({ points }: { points: FinNetWorth['history'] }) {
  if (points.length < 2) return null
  const [w, h] = [300, 40]
  const values = points.map((p) => p.net)
  const [lo, hi] = [Math.min(...values), Math.max(...values)]
  const y = (v: number) => (hi === lo ? h / 2 : h - 2 - ((v - lo) / (hi - lo)) * (h - 4))
  const d = values.map((v, i) => `${i === 0 ? 'M' : 'L'}${((i / (values.length - 1)) * w).toFixed(1)},${y(v).toFixed(1)}`).join(' ')
  return (
    <svg role="img" aria-label="Net worth over the last 12 months" viewBox={`0 0 ${w} ${h}`} preserveAspectRatio="none" className="h-10 w-full">
      <path d={d} fill="none" stroke="#38bdf8" strokeWidth={1.5} vectorEffect="non-scaling-stroke" />
    </svg>
  )
}

function AssetList({
  title,
  assets,
  base,
  label,
  onOpen,
  onDelete,
}: {
  title: string
  assets: FinAsset[]
  base: string
  label: (a: FinAsset) => string
  onOpen: (id: string) => void
  onDelete: (a: FinAsset) => void
}) {
  const id = useId()
  if (assets.length === 0) return null
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h2 id={id} className="text-sm font-semibold text-fg-muted">
        {title}
      </h2>
      <ul className="flex flex-col gap-2">
        {assets.map((a) => (
          <li key={a.id} aria-label={a.name} className="flex flex-wrap items-center gap-3 rounded-[10px] border border-border bg-surface px-4 py-3">
            <button type="button" onClick={() => onOpen(a.id)} className="font-medium hover:text-green-300">
              {a.name}
            </button>
            <span className="text-xs text-fg-muted">{label(a)}</span>
            {a.archived && <span className="rounded-full border border-border px-2 py-0.5 text-xs text-fg-muted">Archived</span>}
            {a.items.length > 0 && <span className="text-xs text-fg-muted">{`${signed(a.monthly_net_base, base)} / month`}</span>}
            <span className="ml-auto tabular text-sm">{a.value === null ? <span className="text-fg-muted">No value</span> : formatMoney(a.value, a.currency)}</span>
            <Button size="sm" variant="ghost" aria-label={`Delete ${a.name}`} onClick={() => onDelete(a)}>
              <Trash2 aria-hidden className="size-3.5" />
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}
