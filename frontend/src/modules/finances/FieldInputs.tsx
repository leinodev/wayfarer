import { useState } from 'react'

import { SelectField, TextField } from '@/components/ui/Field'

import type { FinField } from './api'

export type FieldValues = Record<string, unknown>

const asText = (v: unknown) => (v === null || v === undefined ? '' : String(v))

/** One labelled input per custom field of the item's categories. Values are keyed by field id. */
export function FieldInputs({
  fields,
  values,
  currency,
  errors,
  hints,
  onChange,
}: {
  fields: FinField[]
  values: FieldValues
  currency: string
  errors: Record<string, string>
  /** Extra help under a field, by field id. */
  hints?: Record<string, string>
  onChange: (fieldId: string, value: unknown) => void
}) {
  // Numbers keep the text as typed ("12." on the way to "12.5"); the parsed value goes up.
  const [drafts, setDrafts] = useState<Record<string, string>>({})
  if (fields.length === 0) return null
  return (
    <div className="grid gap-4 sm:grid-cols-2">
      {fields.map((f) => {
        const common = {
          label: f.label,
          error: errors[f.id],
          hint: f.required ? 'Required' : hints?.[f.id],
          value: asText(values[f.id]),
        }
        switch (f.type) {
          case 'select':
            return (
              <SelectField key={f.id} {...common} onChange={(e) => onChange(f.id, e.target.value || null)}>
                <option value="">—</option>
                {(f.options ?? []).map((o) => (
                  <option key={o} value={o}>
                    {o}
                  </option>
                ))}
              </SelectField>
            )
          case 'boolean':
            return (
              <label key={f.id} className="flex items-center gap-2 self-end pb-2 text-sm">
                <input
                  type="checkbox"
                  checked={values[f.id] === true}
                  onChange={(e) => onChange(f.id, e.target.checked)}
                  className="accent-green-500"
                />
                {f.label}
              </label>
            )
          case 'number':
          case 'money':
            return (
              <TextField
                key={f.id}
                {...common}
                value={drafts[f.id] ?? common.value}
                inputMode="decimal"
                hint={f.type === 'money' ? `In ${currency}` : common.hint}
                onChange={(e) => {
                  const text = e.target.value
                  setDrafts((prev) => ({ ...prev, [f.id]: text }))
                  const raw = text.replace(',', '.')
                  onChange(f.id, raw === '' ? null : Number.isNaN(Number(raw)) ? raw : Number(raw))
                }}
              />
            )
          default:
            return (
              <TextField
                key={f.id}
                {...common}
                type={f.type === 'date' ? 'date' : f.type === 'url' ? 'url' : 'text'}
                maxLength={f.type === 'url' ? 2000 : 500}
                onChange={(e) => onChange(f.id, e.target.value || null)}
              />
            )
        }
      })}
    </div>
  )
}
