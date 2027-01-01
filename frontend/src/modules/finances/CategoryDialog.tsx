import { ArrowDown, ArrowUp, Trash2 } from 'lucide-react'
import { useId, useState, type FormEvent } from 'react'

import { ApiError, errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog, Dialog } from '@/components/ui/Dialog'
import { FormError, SelectField, TextField } from '@/components/ui/Field'
import { GROUP_COLORS, type GroupColor } from '@/features/groups/groupColors'

import {
  useAddField,
  useCategories,
  useDeleteField,
  useSaveCategory,
  useUpdateField,
  type FieldType,
  type FinCategory,
  type FinField,
  type Frequency,
} from './api'
import { FREQUENCIES } from './money'

const FIELD_TYPES: { value: FieldType; label: string }[] = [
  { value: 'text', label: 'Text' },
  { value: 'number', label: 'Number' },
  { value: 'money', label: 'Money' },
  { value: 'date', label: 'Date' },
  { value: 'select', label: 'Choice' },
  { value: 'boolean', label: 'Yes / no' },
  { value: 'url', label: 'Link' },
]
const typeLabel = (t: FieldType) => FIELD_TYPES.find((f) => f.value === t)?.label ?? t

const parseDays = (raw: string) =>
  raw
    .split(',')
    .map((s) => s.trim())
    .filter(Boolean)
    .map(Number)

export function CategoryDialog({ open, onClose, categoryId }: { open: boolean; onClose: () => void; categoryId?: string }) {
  const categories = useCategories()
  const category = categories.data?.find((c) => c.id === categoryId)
  return (
    <Dialog open={open} onClose={onClose} title={categoryId ? 'Edit category' : 'New category'} size="lg">
      {categoryId && !category ? null : (
        <div className="flex flex-col gap-5">
          <CategoryForm category={category} onClose={onClose} />
          {category && <FieldsEditor category={category} />}
        </div>
      )}
    </Dialog>
  )
}

function CategoryForm({ category, onClose }: { category?: FinCategory; onClose: () => void }) {
  const save = useSaveCategory(category?.id)
  const [name, setName] = useState(category?.name ?? '')
  const [color, setColor] = useState<GroupColor>((category?.color as GroupColor) ?? 'sky')
  const [appliesTo, setAppliesTo] = useState(category?.applies_to ?? 'both')
  const [frequency, setFrequency] = useState<Frequency | ''>(category?.default_frequency ?? '')
  const [days, setDays] = useState((category?.default_reminder_days ?? []).join(', '))
  const [errors, setErrors] = useState<Record<string, string>>({})
  const server = fieldErrors(save.error)
  const conflict = save.error instanceof ApiError && save.error.status === 409 ? save.error.message : undefined
  const shown = { ...server, ...errors }
  const general = save.isError && !conflict && Object.keys(server).length === 0 ? errorMessage(save.error) : null

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const problems: Record<string, string> = {}
    if (!name.trim()) problems.name = 'Give the category a name'
    const reminderDays = parseDays(days)
    if (reminderDays.some((d) => !Number.isInteger(d) || d < 0 || d > 60) || reminderDays.length > 5)
      problems.default_reminder_days = 'Up to 5 whole numbers from 0 to 60, separated by commas'
    setErrors(problems)
    if (Object.keys(problems).length > 0) return
    save.mutate(
      {
        name: name.trim(),
        color,
        applies_to: appliesTo,
        default_frequency: frequency || null,
        default_reminder_days: reminderDays.length ? reminderDays : null,
      },
      { onSuccess: () => !category && onClose() },
    )
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <FormError message={general} />
      <div className="grid gap-4 sm:grid-cols-2">
        <TextField label="Name" value={name} maxLength={60} error={shown.name ?? conflict} onChange={(e) => setName(e.target.value)} />
        <SelectField label="Colour" value={color} onChange={(e) => setColor(e.target.value as GroupColor)}>
          {GROUP_COLORS.map((c) => (
            <option key={c} value={c}>
              {c[0].toUpperCase() + c.slice(1)}
            </option>
          ))}
        </SelectField>
        <SelectField label="Applies to" value={appliesTo} onChange={(e) => setAppliesTo(e.target.value as typeof appliesTo)}>
          <option value="both">Income and expenses</option>
          <option value="income">Income only</option>
          <option value="expense">Expenses only</option>
        </SelectField>
        <SelectField label="Default frequency" value={frequency} onChange={(e) => setFrequency(e.target.value as Frequency | '')}>
          <option value="">None</option>
          {FREQUENCIES.map((f) => (
            <option key={f.value} value={f.value}>
              {f.label}
            </option>
          ))}
        </SelectField>
        <TextField
          label="Default reminder days"
          hint="e.g. 10, 5, 3"
          value={days}
          error={shown.default_reminder_days}
          onChange={(e) => setDays(e.target.value)}
        />
      </div>
      <div className="flex justify-end gap-2">
        <Button type="button" variant="ghost" onClick={onClose}>
          {category ? 'Close' : 'Cancel'}
        </Button>
        <Button type="submit" loading={save.isPending}>
          {category ? 'Save' : 'Create category'}
        </Button>
      </div>
    </form>
  )
}

function FieldsEditor({ category }: { category: FinCategory }) {
  const add = useAddField(category.id)
  const update = useUpdateField(category.id)
  const remove = useDeleteField(category.id)
  const [label, setLabel] = useState('')
  const [type, setType] = useState<FieldType>('text')
  const [options, setOptions] = useState('')
  const [required, setRequired] = useState(false)
  const [deleting, setDeleting] = useState<FinField | null>(null)
  const headingId = useId()
  const errors = fieldErrors(add.error)
  const fields = category.fields

  const submit = () => {
    if (!label.trim()) return
    const choices = options.split(',').map((o) => o.trim()).filter(Boolean)
    add.mutate(
      { label: label.trim(), type, ...(type === 'select' ? { options: choices } : {}), required },
      {
        onSuccess: () => {
          setLabel('')
          setOptions('')
          setRequired(false)
        },
      },
    )
  }

  const move = (index: number, by: -1 | 1) => {
    const other = fields[index + by]
    if (!other) return
    update.mutate({ id: fields[index].id, sort_order: other.sort_order })
    update.mutate({ id: other.id, sort_order: fields[index].sort_order })
  }

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-3 rounded-[10px] border border-border p-3">
      <h3 id={headingId} className="text-sm font-semibold">
        Fields
      </h3>
      {fields.length === 0 ? (
        <p className="text-sm text-fg-muted">Items in this category have no extra fields yet.</p>
      ) : (
        <ul className="flex flex-col">
          {fields.map((f, i) => (
            <li key={f.id} className="flex items-center gap-2 py-1 text-sm">
              <span className="font-medium">{f.label}</span>
              <span className="text-xs text-fg-muted">
                {typeLabel(f.type)}
                {f.options?.length ? `: ${f.options.join(', ')}` : ''}
                {f.required ? ' · required' : ''}
              </span>
              <span className="ml-auto flex gap-0.5">
                <Button size="sm" variant="ghost" aria-label={`Move ${f.label} up`} disabled={i === 0} onClick={() => move(i, -1)}>
                  <ArrowUp aria-hidden className="size-3.5" />
                </Button>
                <Button
                  size="sm"
                  variant="ghost"
                  aria-label={`Move ${f.label} down`}
                  disabled={i === fields.length - 1}
                  onClick={() => move(i, 1)}
                >
                  <ArrowDown aria-hidden className="size-3.5" />
                </Button>
                <Button size="sm" variant="ghost" aria-label={`Delete ${f.label}`} onClick={() => setDeleting(f)}>
                  <Trash2 aria-hidden className="size-3.5" />
                </Button>
              </span>
            </li>
          ))}
        </ul>
      )}
      <FormError message={add.isError && Object.keys(errors).length === 0 ? errorMessage(add.error) : null} />
      <div className="grid items-end gap-2 sm:grid-cols-[2fr_1fr_auto]">
        <TextField label="New field" value={label} maxLength={60} error={errors.label} onChange={(e) => setLabel(e.target.value)} />
        <SelectField label="Type" value={type} onChange={(e) => setType(e.target.value as FieldType)}>
          {FIELD_TYPES.map((t) => (
            <option key={t.value} value={t.value}>
              {t.label}
            </option>
          ))}
        </SelectField>
        <label className="flex items-center gap-2 pb-2.5 text-sm">
          <input type="checkbox" checked={required} onChange={(e) => setRequired(e.target.checked)} className="accent-green-500" />
          Required
        </label>
      </div>
      {type === 'select' && (
        <TextField
          label="Options"
          hint="Separate choices with commas"
          value={options}
          error={errors.options}
          onChange={(e) => setOptions(e.target.value)}
        />
      )}
      <div>
        <Button type="button" variant="secondary" onClick={submit} disabled={!label.trim()} loading={add.isPending}>
          Add field
        </Button>
      </div>
      <ConfirmDialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={() => deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })}
        title={`Delete ${deleting?.label ?? 'field'}?`}
        description="Its values are removed from every item in this category."
        pending={remove.isPending}
      />
    </section>
  )
}
