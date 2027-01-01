import { Trash2 } from 'lucide-react'
import { useId, useMemo, useState, type FormEvent } from 'react'
import { Link } from 'react-router'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError, SelectField, TextareaField, TextField } from '@/components/ui/Field'
import { useGoals } from '@/features/goals/api'
import { formatDate } from '@/lib/format'

import {
  useAsset,
  useAssetTypes,
  useCurrencies,
  useDeleteValuation,
  useFinanceSettings,
  useSaveAsset,
  useValuations,
  type AssetType,
  type FinAsset,
  type FinAssetType,
  type FinField,
} from './api'
import { FieldInputs, type FieldValues } from './FieldInputs'
import { formatMoney, frequencyLabel, signedMoney } from './money'

const today = () => new Date().toISOString().slice(0, 10)

/** Built-in asset fields in the shape FieldInputs renders; values are keyed by the field key. */
function typeFields(type: FinAssetType | undefined): FinField[] {
  return (type?.fields ?? []).map((f, i) => ({
    id: f.key,
    key: f.key,
    label: f.label,
    type: f.type,
    options: f.options,
    required: false,
    sort_order: i,
  }))
}

/** Asset types grouped as the server lists them, for <optgroup>s. */
function groupTypes(types: FinAssetType[]) {
  const groups = new Map<string, FinAssetType[]>()
  for (const t of types) groups.set(t.group, [...(groups.get(t.group) ?? []), t])
  return [...groups]
}

export function AssetDialog({ open, onClose, asset }: { open: boolean; onClose: () => void; asset?: FinAsset }) {
  return (
    <Dialog open={open} onClose={onClose} title={asset ? 'Edit asset' : 'New asset'} size="lg">
      <AssetForm asset={asset} onClose={onClose} />
    </Dialog>
  )
}

function AssetForm({ asset, onClose }: { asset?: FinAsset; onClose: () => void }) {
  const types = useAssetTypes()
  const currencies = useCurrencies()
  const settings = useFinanceSettings()
  const goals = useGoals({})
  const fresh = useAsset(asset?.id, asset)
  const save = useSaveAsset(asset?.id)

  const [type, setType] = useState<AssetType>(asset?.type ?? 'current_account')
  const [name, setName] = useState(asset?.name ?? '')
  const [currency, setCurrency] = useState(asset?.currency ?? '')
  const [value, setValue] = useState(asset?.value != null ? String(asset.value) : '')
  const [valueOn, setValueOn] = useState(today())
  const [acquiredOn, setAcquiredOn] = useState(asset?.acquired_on ?? '')
  const [acquiredPrice, setAcquiredPrice] = useState(asset?.acquired_price != null ? String(asset.acquired_price) : '')
  const [goalId, setGoalId] = useState(asset?.goal_id ?? '')
  const [details, setDetails] = useState<FieldValues>(asset?.details ?? {})
  const [notes, setNotes] = useState(asset?.notes ?? '')
  const [archived, setArchived] = useState(asset?.archived ?? false)
  const [errors, setErrors] = useState<Record<string, string>>({})

  const typeDef = types.data?.find((t) => t.type === type)
  const fields = useMemo(() => typeFields(typeDef), [typeDef])
  const effectiveCurrency = currency || settings.data?.base_currency || 'EUR'
  const server = fieldErrors(save.error)
  const shown = { ...server, ...errors }
  const general = save.isError && Object.keys(server).length === 0 ? errorMessage(save.error) : null
  const valueChanged = value.trim() !== (asset?.value != null ? String(asset.value) : '')

  const amount = (text: string) => text.trim().replace(',', '.')
  const isAmount = (text: string) => {
    const n = Number(amount(text))
    return amount(text) !== '' && Number.isFinite(n) && n >= 0
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const problems: Record<string, string> = {}
    if (!name.trim()) problems.name = 'Give it a name'
    if (value.trim() && !isAmount(value)) problems.value = 'Enter an amount of zero or more, or leave it empty'
    if (acquiredPrice.trim() && !isAmount(acquiredPrice)) problems.acquired_price = 'Enter an amount of zero or more'
    for (const f of typeDef?.fields ?? []) {
      const v = details[f.key]
      // Mirrors the server: account fields take the last four digits, never a full number.
      if (f.key === 'last4' && typeof v === 'string' && v !== '' && !/^\d{4}$/.test(v)) problems.last4 = f.hint ?? 'Four digits'
    }
    setErrors(problems)
    if (Object.keys(problems).length > 0) return
    const own = new Set(fields.map((f) => f.key))
    const cleanDetails = Object.fromEntries(Object.entries(details).filter(([k, v]) => own.has(k) && v !== null && v !== ''))
    const common = {
      type,
      name: name.trim(),
      currency: effectiveCurrency,
      acquired_on: acquiredOn || null,
      acquired_price: acquiredPrice.trim() ? amount(acquiredPrice) : null,
      goal_id: goalId || null,
      details: cleanDetails,
      notes,
    }
    if (!asset) {
      save.mutate({ ...common, value: value.trim() ? amount(value) : null, value_on: valueOn || null }, { onSuccess: onClose })
      return
    }
    // A changed value is recorded as a new dated valuation; history stays.
    const valueUpdate = valueChanged && value.trim() ? { value: amount(value), value_on: valueOn || null } : {}
    save.mutate({ ...common, ...valueUpdate, archived }, { onSuccess: onClose })
  }

  return (
    <div className="flex flex-col gap-5">
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={general} />
        <div className="grid gap-4 sm:grid-cols-2">
          <SelectField label="Type" value={type} error={shown.type} onChange={(e) => setType(e.target.value as AssetType)}>
            {groupTypes(types.data ?? []).map(([group, list]) => (
              <optgroup key={group} label={group}>
                {list.map((t) => (
                  <option key={t.type} value={t.type}>
                    {t.label}
                  </option>
                ))}
              </optgroup>
            ))}
          </SelectField>
          <TextField label="Name" value={name} maxLength={120} error={shown.name} onChange={(e) => setName(e.target.value)} />
        </div>

        <div className="grid gap-4 sm:grid-cols-[2fr_1fr_1fr]">
          <TextField
            label="Value"
            inputMode="decimal"
            value={value}
            error={shown.value}
            hint={typeDef?.liability ? 'What is still owed. Optional.' : 'Optional: leave empty if it has no value of its own.'}
            onChange={(e) => setValue(e.target.value)}
          />
          <SelectField label="Currency" value={effectiveCurrency} error={shown.currency} onChange={(e) => setCurrency(e.target.value)}>
            {(currencies.data ?? [effectiveCurrency]).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </SelectField>
          <TextField label="Value as of" type="date" value={valueOn} error={shown.value_on} onChange={(e) => setValueOn(e.target.value)} />
        </div>

        <FieldInputs
          fields={fields}
          values={details}
          currency={effectiveCurrency}
          errors={shown}
          hints={Object.fromEntries((typeDef?.fields ?? []).filter((f) => f.hint).map((f) => [f.key, f.hint as string]))}
          onChange={(key, v) => setDetails((prev) => ({ ...prev, [key]: v }))}
        />

        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="Acquired on" type="date" value={acquiredOn} error={shown.acquired_on} onChange={(e) => setAcquiredOn(e.target.value)} />
          <TextField
            label="Paid"
            inputMode="decimal"
            value={acquiredPrice}
            error={shown.acquired_price}
            hint={`In ${effectiveCurrency}`}
            onChange={(e) => setAcquiredPrice(e.target.value)}
          />
        </div>

        <SelectField label="Goal" value={goalId} error={shown.goal_id} onChange={(e) => setGoalId(e.target.value)}>
          <option value="">No goal</option>
          {(goals.data ?? []).map((g) => (
            <option key={g.id} value={g.id}>
              {g.title}
            </option>
          ))}
        </SelectField>

        <TextareaField label="Notes" value={notes} maxLength={5000} onChange={(e) => setNotes(e.target.value)} />

        {asset && (
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={archived} onChange={(e) => setArchived(e.target.checked)} className="accent-green-500" />
            Archived (sold or closed): hidden and left out of net worth
          </label>
        )}

        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={save.isPending}>
            {asset ? 'Save' : 'Create asset'}
          </Button>
        </div>
      </form>
      {fresh.data && <ValueHistory asset={fresh.data} />}
      {fresh.data && <Generates asset={fresh.data} base={settings.data?.base_currency ?? 'EUR'} />}
    </div>
  )
}

function ValueHistory({ asset }: { asset: FinAsset }) {
  const id = useId()
  const valuations = useValuations(asset.id)
  const remove = useDeleteValuation(asset.id)
  if (!valuations.data?.length) return null
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h3 id={id} className="text-sm font-medium">
        Value history
      </h3>
      <ul className="flex flex-col divide-y divide-border rounded-[10px] border border-border">
        {valuations.data.map((v) => (
          <li key={v.id} className="flex items-center gap-3 px-3 py-1.5 text-sm">
            <span className="text-fg-muted">{formatDate(v.valued_on)}</span>
            <span className="ml-auto tabular">{formatMoney(v.value, asset.currency)}</span>
            <Button
              size="sm"
              variant="ghost"
              aria-label={`Delete value from ${formatDate(v.valued_on)}`}
              onClick={() => remove.mutate(v.id)}
              disabled={remove.isPending}
            >
              <Trash2 aria-hidden className="size-3.5" />
            </Button>
          </li>
        ))}
      </ul>
    </section>
  )
}

function Generates({ asset, base }: { asset: FinAsset; base: string }) {
  const id = useId()
  if (asset.items.length === 0) return null
  const net = asset.monthly_net_base
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h3 id={id} className="text-sm font-medium">
        Generates
      </h3>
      <ul className="flex flex-col gap-1 text-sm">
        {asset.items.map((i) => (
          <li key={i.id} className="flex items-center gap-2">
            <Link to={`/finances?tab=items&item=${i.id}`} className="font-medium hover:text-green-300">
              {i.title}
            </Link>
            <span className="text-xs text-fg-muted">{frequencyLabel(i.frequency)}</span>
            <span className="ml-auto tabular text-fg-muted">
              {i.monthly_base === null ? '—' : `${signedMoney(i.monthly_base, base, i.kind)} / month`}
            </span>
          </li>
        ))}
      </ul>
      <p className="text-sm">
        Net: <span className="tabular font-medium">{`${net < 0 ? '−' : '+'}${formatMoney(Math.abs(net), base)} / month`}</span>
      </p>
    </section>
  )
}
