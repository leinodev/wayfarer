import { FileText } from 'lucide-react'
import { useId, type ReactNode } from 'react'
import { Link } from 'react-router'

import { Card } from '@/components/ui/Card'
import { linkMeta, type LinkKind } from '@/features/goals/linkMeta'

import type { Artefact } from './api'

type Related = Artefact['related'][number]

/** How this artefact's goal relates to the other one: "supports", "is a subtask of", … */
function relation({ via, direction }: Pick<Related, 'via' | 'direction'>): string {
  if (via === 'subtask') return direction === 'incoming' ? 'is a subtask of' : 'has subtask'
  const meta = linkMeta(via as LinkKind)
  return direction === 'incoming' ? meta.incoming : meta.outgoing
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  const id = useId()
  return (
    <section aria-labelledby={id} className="flex flex-col gap-2">
      <h3 id={id} className="text-xs font-medium uppercase tracking-wide text-fg-faint">
        {title}
      </h3>
      <ul className="flex flex-col gap-1.5">{children}</ul>
    </section>
  )
}

function ArtefactRow({ id, title, detail }: { id: string; title: string; detail?: string }) {
  return (
    <li className="flex items-start gap-2 text-sm">
      <FileText aria-hidden className="mt-0.5 size-4 shrink-0 text-fg-muted" />
      <span className="min-w-0">
        <Link to={`/artefacts/${id}`} className="block truncate font-medium hover:text-green-300">
          {title}
        </Link>
        {detail && <span className="block text-xs text-fg-muted">{detail}</span>}
      </span>
    </li>
  )
}

/** Backlinks and the artefacts of connected goals: the artefact's place in the shadow graph. */
export function ArtefactLinks({ artefact }: { artefact: Artefact }) {
  const { backlinks, related } = artefact
  const ours = artefact.goal?.title ?? 'This goal'
  return (
    <Card className="flex flex-col gap-4">
      <h2 className="text-sm font-medium text-fg-muted">Connections</h2>
      {backlinks.length === 0 && related.length === 0 && (
        <p className="text-sm text-fg-muted">No connections yet. Link one with [[ ]] or connect its goal.</p>
      )}
      {backlinks.length > 0 && (
        <Section title="Linked from">
          {backlinks.map((b) => (
            <ArtefactRow key={b.id} id={b.id} title={b.title} />
          ))}
        </Section>
      )}
      {related.length > 0 && (
        <Section title="Related through goals">
          {related.map((r) => (
            <ArtefactRow
              key={`${r.artefact.id}:${r.via}`}
              id={r.artefact.id}
              title={r.artefact.title}
              detail={`${ours} ${relation(r)} ${r.goal.title}`}
            />
          ))}
        </Section>
      )}
    </Card>
  )
}
