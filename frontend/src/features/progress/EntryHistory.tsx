import { subDays } from 'date-fns'
import { ChevronLeft, ChevronRight, Pencil, Plus, Trash2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { format } from 'date-fns'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { controlClass, FormError, TextField } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { useToday } from '@/features/auth/api'
import type { GoalDetail } from '@/features/goals/api'
import { monthOf, monthRange, parseISODate, shiftMonth, toISODate } from '@/lib/dates'
import { formatNumber } from '@/lib/format'

import { useDeleteEntry, useEntries, useSetEntry, type Entry } from './api'

const short = (iso: string) => format(parseISODate(iso), 'MMM d')
const long = (iso: string) => format(parseISODate(iso), 'EEE, MMM d')

export function EntryHistory({ goal }: { goal: GoalDetail }) {
  const today = useToday()
  const [month, setMonth] = useState(() => monthOf(today))
  const range = monthRange(month, today)
  const entries = useEntries(goal.id, range)
  const setEntry = useSetEntry(goal.id)
  const deleteEntry = useDeleteEntry(goal.id)
  const [editing, setEditing] = useState<string | null>(null)
  const [adding, setAdding] = useState(false)

  const monthName = format(parseISODate(month), 'MMMM')
  const atCurrentMonth = month === monthOf(today)
  const failed = setEntry.isError || deleteEntry.isError
  const unit = goal.unit ? ` ${goal.unit}` : ''

  return (
    <Card className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-sm font-medium text-fg-muted">Progress log</h2>
        <div className="flex items-center gap-1">
          <Button variant="ghost" size="sm" aria-label="Previous month" onClick={() => setMonth(shiftMonth(month, -1))}>
            <ChevronLeft aria-hidden className="size-4" />
          </Button>
          <span className="w-32 text-center text-sm tabular">{format(parseISODate(month), 'MMMM yyyy')}</span>
          <Button
            variant="ghost"
            size="sm"
            aria-label="Next month"
            disabled={atCurrentMonth}
            onClick={() => setMonth(shiftMonth(month, 1))}
          >
            <ChevronRight aria-hidden className="size-4" />
          </Button>
          <Button variant="secondary" size="sm" className="ml-2" onClick={() => setAdding(true)}>
            <Plus aria-hidden className="size-4" />
            Add entry
          </Button>
        </div>
      </div>

      {failed && <FormError message="Couldn't save that change. Please try again." />}

      {adding && (
        <AddEntryForm
          today={today}
          earliest={toISODate(subDays(parseISODate(goal.start_date), 365))}
          pending={setEntry.isPending}
          onCancel={() => setAdding(false)}
          onSave={(date, value, note) =>
            setEntry.mutate({ date, value, note }, { onSuccess: () => setAdding(false) })
          }
        />
      )}

      {entries.isPending ? (
        <Spinner />
      ) : entries.data && entries.data.length > 0 ? (
        <table className="w-full text-sm">
          <tbody>
            {entries.data.map((entry) =>
              editing === entry.entry_date ? (
                <EditRow
                  key={entry.entry_date}
                  entry={entry}
                  onCancel={() => setEditing(null)}
                  onSave={(value, note) => {
                    setEditing(null)
                    setEntry.mutate({ date: entry.entry_date, value, note })
                  }}
                />
              ) : (
                <tr key={entry.entry_date} className="border-t border-border first:border-0">
                  <td className="py-2 pr-3 whitespace-nowrap text-fg-muted">{long(entry.entry_date)}</td>
                  <td className="py-2 pr-3 whitespace-nowrap tabular">
                    {formatNumber(entry.value)}
                    {unit}
                  </td>
                  <td className="w-full py-2 pr-3 text-fg-muted">{entry.note}</td>
                  <td className="py-2 whitespace-nowrap">
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={`Edit ${short(entry.entry_date)}`}
                      onClick={() => setEditing(entry.entry_date)}
                    >
                      <Pencil aria-hidden className="size-3.5" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="sm"
                      aria-label={`Delete ${short(entry.entry_date)}`}
                      onClick={() => deleteEntry.mutate({ date: entry.entry_date })}
                    >
                      <Trash2 aria-hidden className="size-3.5" />
                    </Button>
                  </td>
                </tr>
              ),
            )}
          </tbody>
        </table>
      ) : (
        <p className="text-sm text-fg-muted">Nothing logged in {monthName}.</p>
      )}
    </Card>
  )
}

function EditRow({
  entry,
  onSave,
  onCancel,
}: {
  entry: Entry
  onSave: (value: number, note: string | null) => void
  onCancel: () => void
}) {
  const [value, setValue] = useState(String(entry.value))
  const [note, setNote] = useState(entry.note ?? '')
  const valid = Number(value) >= 0 && value.trim() !== ''
  return (
    <tr className="border-t border-border first:border-0">
      <td className="py-2 pr-3 whitespace-nowrap text-fg-muted">{long(entry.entry_date)}</td>
      <td className="py-2 pr-3">
        <input
          aria-label="Value"
          type="number"
          min={0}
          step="any"
          value={value}
          onChange={(e) => setValue(e.target.value)}
          className={`${controlClass} h-8 w-24`}
        />
      </td>
      <td className="py-2 pr-3">
        <input aria-label="Note" value={note} onChange={(e) => setNote(e.target.value)} className={`${controlClass} h-8`} />
      </td>
      <td className="py-2 whitespace-nowrap">
        <Button size="sm" disabled={!valid} onClick={() => onSave(Number(value), note.trim() || null)}>
          Save
        </Button>
        <Button size="sm" variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </td>
    </tr>
  )
}

function AddEntryForm({
  today,
  earliest,
  pending,
  onSave,
  onCancel,
}: {
  today: string
  earliest: string
  pending: boolean
  onSave: (date: string, value: number, note: string | null) => void
  onCancel: () => void
}) {
  const [date, setDate] = useState(today)
  const [value, setValue] = useState('')
  const [note, setNote] = useState('')
  const [error, setError] = useState<string>()

  const submit = (e: FormEvent) => {
    e.preventDefault()
    if (!(Number(value) > 0)) return setError('Enter a value above 0')
    if (!date || date > today || date < earliest) return setError('Pick a day between the goal start and today')
    onSave(date, Number(value), note.trim() || null)
  }

  return (
    <form aria-label="Add entry" noValidate onSubmit={submit} className="grid gap-3 rounded-lg bg-surface-2 p-3 sm:grid-cols-[10rem_7rem_1fr_auto] sm:items-end">
      <TextField label="Day" type="date" min={earliest} max={today} value={date} onChange={(e) => setDate(e.target.value)} />
      <TextField label="Value" type="number" min={0} step="any" value={value} error={error} onChange={(e) => setValue(e.target.value)} />
      <TextField label="Note" value={note} onChange={(e) => setNote(e.target.value)} />
      <div className="flex gap-2">
        <Button type="submit" size="md" loading={pending}>
          Save entry
        </Button>
        <Button variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </form>
  )
}
