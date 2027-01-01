import { X } from 'lucide-react'
import { useId, useState } from 'react'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, SelectField, TextField } from '@/components/ui/Field'

import { useCreateLink, useDeleteLink, useFinanceItems, type FinItem } from './api'
import { formatMoney } from './money'

/** Which incomes pay for this expense (or which expenses this income pays for). */
export function LinksEditor({ item }: { item: FinItem }) {
  const isIncome = item.kind === 'income'
  const title = isIncome ? 'Funds' : 'Funded by'
  const links = isIncome ? item.funds : item.funded_by
  const others = useFinanceItems({ kind: isIncome ? 'expense' : 'income' })
  const create = useCreateLink()
  const remove = useDeleteLink()
  const [other, setOther] = useState('')
  const [share, setShare] = useState('')
  const [amount, setAmount] = useState('')
  const headingId = useId()

  const taken = new Set(links.map((l) => l.id))
  const options = (others.data ?? []).filter((o) => !taken.has(o.id))

  const add = () => {
    if (!other) return
    const pair = isIncome ? { income_id: item.id, expense_id: other } : { income_id: other, expense_id: item.id }
    create.mutate(
      { ...pair, ...(share ? { share_pct: share } : {}), ...(amount ? { amount } : {}) },
      {
        onSuccess: () => {
          setOther('')
          setShare('')
          setAmount('')
        },
      },
    )
  }

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-2 rounded-[10px] border border-border p-3">
      <h3 id={headingId} className="text-sm font-semibold">
        {title}
      </h3>
      {links.length === 0 ? (
        <p className="text-sm text-fg-muted">No connections yet.</p>
      ) : (
        <ul className="flex flex-col">
          {links.map((l) => (
            <li key={l.link_id} className="flex items-center gap-2 py-1 text-sm">
              <span className="truncate">{l.title}</span>
              <span className="text-xs text-fg-muted">
                {l.share_pct !== null ? `${l.share_pct}%` : l.amount !== null ? formatMoney(l.amount, item.currency) : 'all'}
              </span>
              <button
                type="button"
                aria-label={`Remove ${l.title}`}
                onClick={() => remove.mutate(l.link_id)}
                className="ml-auto rounded p-1 text-fg-muted hover:bg-surface-2 hover:text-fg"
              >
                <X aria-hidden className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <FormError message={create.isError ? errorMessage(create.error) : remove.isError ? errorMessage(remove.error) : null} />
      <div className="grid items-end gap-2 sm:grid-cols-[2fr_1fr_1fr_auto]">
        <SelectField label="Connect" value={other} onChange={(e) => setOther(e.target.value)}>
          <option value="">Choose…</option>
          {options.map((o) => (
            <option key={o.id} value={o.id}>
              {o.title}
            </option>
          ))}
        </SelectField>
        <TextField
          label="Share %"
          inputMode="decimal"
          value={share}
          disabled={!!amount}
          onChange={(e) => setShare(e.target.value)}
        />
        <TextField
          label="Or amount"
          inputMode="decimal"
          value={amount}
          disabled={!!share}
          onChange={(e) => setAmount(e.target.value)}
        />
        <Button type="button" variant="secondary" onClick={add} disabled={!other} loading={create.isPending}>
          Add
        </Button>
      </div>
    </section>
  )
}
