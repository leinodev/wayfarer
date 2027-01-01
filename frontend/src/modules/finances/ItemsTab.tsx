import { Plus, Wallet } from 'lucide-react'
import { useId, useState } from 'react'

import { Button } from '@/components/ui/Button'
import { EmptyState } from '@/components/ui/EmptyState'
import { SelectField, TextField } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { formatDate } from '@/lib/format'
import { useDebounced } from '@/lib/useDebounced'

import { useCategories, useFinanceItem, useFinanceItems, useFinanceSettings, type FinItem, type ItemKind } from './api'
import { ItemDialog } from './ItemDialog'
import { formatMoney, frequencyLabel } from './money'

export function ItemsTab({ openItemId, onOpenItem }: { openItemId?: string | null; onOpenItem?: (id: string | null) => void }) {
  const [q, setQ] = useState('')
  const [kind, setKind] = useState<ItemKind | ''>('')
  const [categoryId, setCategoryId] = useState('')
  const [creating, setCreating] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const search = useDebounced(q, 250)
  const items = useFinanceItems({ q: search, kind: kind || undefined, categoryId: categoryId || undefined })
  const categories = useCategories()
  const settings = useFinanceSettings()
  const base = settings.data?.base_currency ?? 'EUR'

  const openId = openItemId ?? editingId
  // A linked item (?item=) may be outside the current filters, so fetch it on its own.
  const listed = items.data?.find((i) => i.id === openId)
  const direct = useFinanceItem(listed ? undefined : (openId ?? undefined))
  const editing = listed ?? direct.data
  const open = (id: string | null) => (onOpenItem ? onOpenItem(id) : setEditingId(id))

  const groups: { kind: ItemKind; title: string }[] = [
    { kind: 'income', title: 'Income' },
    { kind: 'expense', title: 'Expenses' },
  ]

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-end gap-3">
        <TextField label="Search" type="search" value={q} onChange={(e) => setQ(e.target.value)} className="w-56" />
        <SelectField label="Kind" value={kind} onChange={(e) => setKind(e.target.value as ItemKind | '')}>
          <option value="">All</option>
          <option value="income">Income</option>
          <option value="expense">Expenses</option>
        </SelectField>
        <SelectField label="Category" value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
          <option value="">Any</option>
          {(categories.data ?? []).map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </SelectField>
        <Button className="ml-auto" onClick={() => setCreating(true)}>
          <Plus aria-hidden className="size-4" />
          New item
        </Button>
      </div>

      {items.isPending ? (
        <Spinner />
      ) : items.isError ? (
        <EmptyState icon={Wallet} title="Couldn't load your items" description="Please try again in a moment." />
      ) : items.data.length === 0 ? (
        <EmptyState
          icon={Wallet}
          title={search || kind || categoryId ? 'Nothing matches' : 'No incomes or expenses yet'}
          description="Add what comes in and what goes out, once or on a schedule."
        />
      ) : (
        groups
          .filter((g) => !kind || g.kind === kind)
          .map((g) => (
            <ItemTable
              key={g.kind}
              title={g.title}
              items={items.data.filter((i) => i.kind === g.kind)}
              base={base}
              onOpen={(i) => open(i.id)}
            />
          ))
      )}

      <ItemDialog open={creating} onClose={() => setCreating(false)} />
      {editing && <ItemDialog key={editing.id} open item={editing} onClose={() => open(null)} />}
    </div>
  )
}

function ItemTable({ title, items, base, onOpen }: { title: string; items: FinItem[]; base: string; onOpen: (i: FinItem) => void }) {
  const id = useId()
  if (items.length === 0) return null
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h2 id={id} className="text-sm font-semibold text-fg-muted">
        {title}
      </h2>
      <div className="overflow-x-auto rounded-[10px] border border-border">
        <table className="w-full text-sm">
          <thead className="bg-surface text-left text-xs text-fg-faint">
            <tr>
              <th className="px-3 py-2 font-medium">Item</th>
              <th className="px-3 py-2 text-right font-medium">Amount</th>
              <th className="px-3 py-2 font-medium">How often</th>
              <th className="px-3 py-2 font-medium">Next</th>
              <th className="px-3 py-2 text-right font-medium">Per month ({base})</th>
            </tr>
          </thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.id} className="border-t border-border">
                <td className="px-3 py-2">
                  <button type="button" onClick={() => onOpen(i)} className="font-medium hover:text-green-300">
                    {i.title}
                  </button>
                  {i.categories.length > 0 && (
                    <span className="ml-2 text-xs text-fg-muted">{i.categories.map((c) => c.name).join(', ')}</span>
                  )}
                  {i.asset && <span className="ml-2 text-xs text-sky-300">from {i.asset.name}</span>}
                </td>
                <td className="px-3 py-2 text-right tabular">{formatMoney(i.amount, i.currency)}</td>
                <td className="px-3 py-2">{frequencyLabel(i.frequency)}</td>
                <td className="px-3 py-2 text-fg-muted">{i.next_occurrence ? formatDate(i.next_occurrence) : '—'}</td>
                <td className="px-3 py-2 text-right tabular text-fg-muted">
                  {i.frequency === 'once' ? '—' : formatMoney(i.monthly_base, base)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  )
}
