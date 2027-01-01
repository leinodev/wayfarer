import { FileText, Plus } from 'lucide-react'
import { useState } from 'react'

import { Dialog } from '@/components/ui/Dialog'
import { controlClass } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { useDebounced } from '@/lib/useDebounced'

import { useArtefacts } from './api'
import { normalizeTitle, titleKey } from './wikilinks'

const FORBIDDEN = /[[\]|#]/

type PickerProps = { onClose: () => void; excludeId: string; onPick: (title: string) => void }

/** Choose an artefact to [[link]]; or link a title that doesn't exist yet. */
export function LinkPicker({ open, ...props }: PickerProps & { open: boolean }) {
  return open ? <PickerPanel {...props} /> : null
}

function PickerPanel({ onClose, excludeId, onPick }: PickerProps) {
  const [query, setQuery] = useState('')
  const q = useDebounced(query.trim(), 200)
  const results = useArtefacts({ q: q || undefined })
  const items = (results.data ?? []).filter((a) => a.id !== excludeId)
  const typed = normalizeTitle(query)
  const exact = items.some((a) => titleKey(a.title) === titleKey(typed))
  const canCreate = typed !== '' && !exact && !FORBIDDEN.test(typed)

  return (
    <Dialog open onClose={onClose} title="Link an artefact" description="Links update the graph when you save.">
      <input
        type="search"
        aria-label="Search artefacts"
        placeholder="Search by title…"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter' && canCreate && items.length === 0) onPick(typed)
        }}
        className={controlClass}
      />
      <ul className="mt-3 flex flex-col gap-1" aria-label="Matching artefacts">
        {items.map((a) => (
          <li key={a.id}>
            <button
              type="button"
              onClick={() => onPick(a.title)}
              className="flex w-full items-start gap-2 rounded-lg px-3 py-2 text-left text-sm hover:bg-surface-2"
            >
              <FileText aria-hidden className="mt-0.5 size-4 shrink-0 text-fg-muted" />
              <span className="min-w-0">
                <span className="block truncate font-medium">{a.title}</span>
                {a.goal && <span className="block truncate text-xs text-fg-muted">{a.goal.title}</span>}
              </span>
            </button>
          </li>
        ))}
        {canCreate && (
          <li>
            <button
              type="button"
              onClick={() => onPick(typed)}
              className="flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm text-green-400 hover:bg-surface-2"
            >
              <Plus aria-hidden className="size-4" />
              Create link to “{typed}”
            </button>
          </li>
        )}
      </ul>
      {results.isPending && <Spinner className="mt-3" label="Searching…" />}
      {!results.isPending && items.length === 0 && !canCreate && (
        <p className="mt-3 text-sm text-fg-muted">No other artefacts yet. Type a title to link one you'll write later.</p>
      )}
    </Dialog>
  )
}
