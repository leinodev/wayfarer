import { formatDistanceToNow } from 'date-fns'
import { FileText, Paperclip, Plus } from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { Spinner } from '@/components/ui/Spinner'

import { useArtefacts } from './api'
import { NewArtefactDialog } from './NewArtefactDialog'

/** The goal page's artefacts card. */
export function GoalArtefacts({ goal }: { goal: { id: string; title: string; artefact_count: number } }) {
  const headingId = useId()
  const [creating, setCreating] = useState(false)
  const artefacts = useArtefacts({ goalId: goal.id })
  const items = artefacts.data ?? []
  const count = artefacts.data ? items.length : goal.artefact_count

  return (
    <section aria-labelledby={headingId}>
      <Card className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-3">
          <h2 id={headingId} className="text-sm font-medium text-fg-muted">
            Artefacts
            {count > 0 && <span className="ml-2 tabular">{count}</span>}
          </h2>
          <Button variant="secondary" size="sm" onClick={() => setCreating(true)}>
            <Plus aria-hidden className="size-4" />
            New artefact
          </Button>
        </div>
        {artefacts.isPending ? (
          <Spinner />
        ) : items.length > 0 ? (
          <ul role="list" className="flex flex-col divide-y divide-border">
            {items.map((a) => (
              <li key={a.id} className="flex items-center gap-3 py-2 text-sm">
                <FileText aria-hidden className="size-4 shrink-0 text-fg-muted" />
                <Link to={`/artefacts/${a.id}`} className="min-w-0 flex-1 truncate font-medium hover:text-green-300">
                  {a.title}
                </Link>
                {a.file_count > 0 && (
                  <span className="flex shrink-0 items-center gap-1 text-xs text-fg-muted">
                    <Paperclip aria-hidden className="size-3" />
                    <span className="tabular">{a.file_count}</span>
                    <span className="sr-only">{a.file_count === 1 ? 'file' : 'files'}</span>
                  </span>
                )}
                <span className="shrink-0 text-xs text-fg-faint">
                  {formatDistanceToNow(new Date(a.updated_at), { addSuffix: true })}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-fg-muted">Keep notes, plans and files for this goal.</p>
        )}
      </Card>
      <NewArtefactDialog open={creating} onClose={() => setCreating(false)} goal={goal} />
    </section>
  )
}
