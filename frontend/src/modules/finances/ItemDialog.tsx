import { X } from 'lucide-react'
import { useEffect, useRef, useState, type FormEvent } from 'react'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError, SelectField, TextareaField, TextField } from '@/components/ui/Field'
import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { useGoals } from '@/features/goals/api'
import { formatDate } from '@/lib/format'
import { useModuleEnabled } from '@/modules/useModules'

import {
  useTripOptions,
  useAssets,
  useCategories,
  useCurrencies,
  useFinanceItem,
  useFinanceSettings,
  useSaveItem,
  type FinCategory,
  type FinItem,
  type Frequency,
  type ItemKind,
} from './api'
import { FieldInputs, type FieldValues } from './FieldInputs'
import { LinksEditor } from './LinksEditor'
import { FREQUENCIES } from './money'

const MAX_REMINDERS = 5

export function ItemDialog({ open, onClose, item }: { open: boolean; onClose: () => void; item?: FinItem }) {
  return (
    <Dialog open={open} onClose={onClose} title={item ? 'Edit item' : 'New item'} size="lg">
      <ItemForm item={item} onClose={onClose} />
    </Dialog>
  )
}

const today = () => new Date().toISOString().slice(0, 10)

function ItemForm({ item, onClose }: { item?: FinItem; onClose: () => void }) {
  const settings = useFinanceSettings()
  const currencies = useCurrencies()
  const categories = useCategories()
  const goals = useGoals({})
  const assets = useAssets()
  const fresh = useFinanceItem(item?.id, item)
  const save = useSaveItem(item?.id)
  // Trips exist only while the travelling module is on; otherwise the field never shows.
  const travel = useModuleEnabled('travelling')
  const tripOptions = useTripOptions(travel)

  const [kind, setKind] = useState<ItemKind>(item?.kind ?? 'expense')
  const [title, setTitle] = useState(item?.title ?? '')
  const [amount, setAmount] = useState(item ? String(item.amount) : '')
  const [currency, setCurrency] = useState(item?.currency ?? '')
  const [frequency, setFrequency] = useState<Frequency | ''>(item?.frequency ?? '')
  const [startDate, setStartDate] = useState(item?.start_date ?? today())
  const [endDate, setEndDate] = useState(item?.end_date ?? '')
  const [reminders, setReminders] = useState<number[]>(item?.reminder_days ?? [])
  const [reminderInput, setReminderInput] = useState('')
  const [goalId, setGoalId] = useState(item?.goal_id ?? '')
  const [assetId, setAssetId] = useState(item?.asset_id ?? '')
  const [categoryIds, setCategoryIds] = useState<string[]>(item?.categories.map((c) => c.id) ?? [])
  const [values, setValues] = useState<FieldValues>(item?.field_values ?? {})
  const [notes, setNotes] = useState(item?.notes ?? '')
  const [tripIds, setTripIds] = useState<Set<string>>(() => new Set(item?.trips.map((t) => t.id)))
  const tripsTouched = useRef(false)
  // Trips can change from a trip dialog: follow the fresh item until the user ticks a box.
  const freshTrips = fresh.data?.trips
  useEffect(() => {
    if (!tripsTouched.current && freshTrips) setTripIds(new Set(freshTrips.map((t) => t.id)))
  }, [freshTrips])
  const [errors, setErrors] = useState<Record<string, string>>({})

  // An archived asset is not listed, but an item already bound to it keeps showing it.
  const bound = item?.asset
  const assetOptions: { id: string; name: string; liability: boolean }[] = [...(assets.data ?? [])]
  if (bound && !assetOptions.some((a) => a.id === bound.id)) assetOptions.push(bound)
  const owned = assetOptions.filter((a) => !a.liability)
  const owed = assetOptions.filter((a) => a.liability)

  const effectiveCurrency = currency || settings.data?.base_currency || 'EUR'
  const available = (categories.data ?? []).filter((c) => c.applies_to === 'both' || c.applies_to === kind)
  const chosen = available.filter((c) => categoryIds.includes(c.id))
  const fields = chosen.flatMap((c) => c.fields)
  const server = fieldErrors(save.error)
  const shown = { ...server, ...errors }
  const general = save.isError && Object.keys(server).length === 0 ? errorMessage(save.error) : null

  const toggleCategory = (c: FinCategory) => {
    if (categoryIds.includes(c.id)) {
      setCategoryIds(categoryIds.filter((id) => id !== c.id))
      return
    }
    setCategoryIds([...categoryIds, c.id])
    // A category's schedule defaults only fill what is still empty.
    if (!frequency && c.default_frequency) setFrequency(c.default_frequency)
    if (reminders.length === 0 && c.default_reminder_days?.length) setReminders(c.default_reminder_days)
  }

  const addReminder = () => {
    const n = Number(reminderInput)
    if (!Number.isInteger(n) || n < 0 || n > 60) {
      setErrors({ ...errors, reminder_days: 'Use a whole number of days from 0 to 60' })
      return
    }
    if (!reminders.includes(n) && reminders.length < MAX_REMINDERS) setReminders([...reminders, n].sort((a, b) => b - a))
    setReminderInput('')
    setErrors((prev) => {
      const next = { ...prev }
      delete next.reminder_days
      return next
    })
  }

  const toggleTrip = (id: string) => {
    tripsTouched.current = true
    setTripIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }
  // Listed trips in list order, plus any bound trip the list doesn't show (kept as it was).
  const chosenTrips = () => {
    const listed = (tripOptions.data ?? []).map((t) => t.id)
    return [...listed.filter((id) => tripIds.has(id)), ...[...tripIds].filter((id) => !listed.includes(id))]
  }

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const problems: Record<string, string> = {}
    if (!title.trim()) problems.title = 'Give it a title'
    const n = Number(amount.replace(',', '.'))
    if (!amount.trim() || !Number.isFinite(n) || n <= 0) problems.amount = 'Enter an amount above zero'
    if (!frequency) problems.frequency = 'Choose how often'
    if (!startDate) problems.start_date = 'Pick a date'
    setErrors(problems)
    if (Object.keys(problems).length > 0) return
    const ownFields = new Set(fields.map((f) => f.id))
    const fieldValues = Object.fromEntries(
      Object.entries(values).filter(([k, v]) => ownFields.has(k) && v !== null && v !== ''),
    )
    save.mutate(
      {
        kind,
        title: title.trim(),
        amount: amount.trim().replace(',', '.'),
        currency: effectiveCurrency,
        frequency: frequency as Frequency,
        start_date: startDate,
        end_date: endDate || null,
        reminder_days: reminders,
        goal_id: goalId || null,
        asset_id: assetId || null,
        category_ids: chosen.map((c) => c.id),
        field_values: fieldValues,
        notes,
        ...(travel ? { trip_ids: chosenTrips() } : {}),
      },
      { onSuccess: onClose },
    )
  }

  return (
    <div className="flex flex-col gap-5">
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={general} />
        <SegmentedControl
          name="item-kind"
          legend="Kind"
          options={[
            { value: 'expense', label: 'Expense' },
            { value: 'income', label: 'Income' },
          ]}
          value={kind}
          onChange={setKind}
        />
        <TextField label="Title" value={title} maxLength={120} error={shown.title} onChange={(e) => setTitle(e.target.value)} />
        <div className="grid gap-4 sm:grid-cols-[2fr_1fr]">
          <TextField
            label="Amount"
            inputMode="decimal"
            value={amount}
            error={shown.amount}
            onChange={(e) => setAmount(e.target.value)}
          />
          <SelectField label="Currency" value={effectiveCurrency} error={shown.currency} onChange={(e) => setCurrency(e.target.value)}>
            {(currencies.data ?? [effectiveCurrency]).map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </SelectField>
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <SelectField
            label="Frequency"
            value={frequency}
            error={shown.frequency}
            onChange={(e) => setFrequency(e.target.value as Frequency | '')}
          >
            <option value="">Choose…</option>
            {FREQUENCIES.map((f) => (
              <option key={f.value} value={f.value}>
                {f.label}
              </option>
            ))}
          </SelectField>
          <TextField
            label={frequency === 'once' ? 'Date' : 'Starts'}
            type="date"
            value={startDate}
            error={shown.start_date}
            onChange={(e) => setStartDate(e.target.value)}
          />
          {frequency !== 'once' && (
            <TextField label="Ends" type="date" value={endDate} error={shown.end_date} onChange={(e) => setEndDate(e.target.value)} />
          )}
        </div>

        {kind === 'expense' && (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">Remind me (days before)</legend>
            <div className="flex flex-wrap items-center gap-1.5">
              {reminders.map((d) => (
                <span key={d} className="flex items-center gap-1 rounded-full border border-border px-2 py-0.5 text-xs">
                  {d === 0 ? 'On the day' : `${d} days`}
                  <button
                    type="button"
                    aria-label={`Remove reminder ${d} days before`}
                    onClick={() => setReminders(reminders.filter((r) => r !== d))}
                    className="text-fg-muted hover:text-fg"
                  >
                    <X aria-hidden className="size-3" />
                  </button>
                </span>
              ))}
            </div>
            {reminders.length < MAX_REMINDERS && (
              <div className="flex items-end gap-2">
                <TextField
                  label="Days before"
                  type="number"
                  min={0}
                  max={60}
                  value={reminderInput}
                  error={shown.reminder_days}
                  onChange={(e) => setReminderInput(e.target.value)}
                  className="w-28"
                />
                <Button type="button" size="md" variant="secondary" onClick={addReminder} disabled={!reminderInput}>
                  Add reminder
                </Button>
              </div>
            )}
          </fieldset>
        )}

        {available.length > 0 && (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">Categories</legend>
            <div className="flex flex-wrap gap-3">
              {available.map((c) => (
                <label key={c.id} className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={categoryIds.includes(c.id)}
                    onChange={() => toggleCategory(c)}
                    className="accent-green-500"
                  />
                  {c.name}
                </label>
              ))}
            </div>
            {shown.category_ids && <p className="text-xs text-red-300">{shown.category_ids}</p>}
          </fieldset>
        )}

        <FieldInputs
          fields={fields}
          values={values}
          currency={effectiveCurrency}
          errors={shown}
          onChange={(id, v) => setValues((prev) => ({ ...prev, [id]: v }))}
        />

        <SelectField label="Goal" value={goalId} error={shown.goal_id} onChange={(e) => setGoalId(e.target.value)}>
          <option value="">No goal</option>
          {(goals.data ?? []).map((g) => (
            <option key={g.id} value={g.id}>
              {g.title}
            </option>
          ))}
        </SelectField>
        {item?.goal_missing && goalId === item.goal_id && (
          <p className="text-xs text-amber-300">The goal this was bound to no longer exists.</p>
        )}

        {travel && (tripOptions.data?.length ?? 0) > 0 && (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-1 text-sm font-medium">Trips</legend>
            {shown.trip_ids && <p className="text-xs text-red-300">{shown.trip_ids}</p>}
            <div className="grid max-h-40 gap-1 overflow-auto sm:grid-cols-2">
              {tripOptions.data?.map((t) => (
                <label key={t.id} className="flex items-center gap-2 text-sm">
                  <input type="checkbox" checked={tripIds.has(t.id)} onChange={() => toggleTrip(t.id)} />
                  <span className="truncate">
                    {t.title} <span className="text-fg-muted">({formatDate(t.start_date)} – {formatDate(t.end_date)})</span>
                  </span>
                </label>
              ))}
            </div>
          </fieldset>
        )}

        {assetOptions.length > 0 && (
          <SelectField label="Comes from asset" value={assetId} error={shown.asset_id} onChange={(e) => setAssetId(e.target.value)}>
            <option value="">No asset</option>
            {owned.length > 0 && (
              <optgroup label="Assets">
                {owned.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </optgroup>
            )}
            {owed.length > 0 && (
              <optgroup label="Liabilities">
                {owed.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                  </option>
                ))}
              </optgroup>
            )}
          </SelectField>
        )}

        <TextareaField label="Notes" value={notes} maxLength={5000} onChange={(e) => setNotes(e.target.value)} />

        <div className="flex justify-end gap-2">
          <Button type="button" variant="ghost" onClick={onClose}>
            Cancel
          </Button>
          <Button type="submit" loading={save.isPending}>
            {item ? 'Save' : 'Create item'}
          </Button>
        </div>
      </form>
      {fresh.data && <LinksEditor item={fresh.data} />}
    </div>
  )
}
