import { Link2, Unlink } from 'lucide-react'
import { useId, useState } from 'react'
import { Link } from 'react-router'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'
import { useGroups } from '@/features/groups/api'
import { groupSwatch, type GroupColor } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'

import { useDeleteLink, type GoalDetail } from './api'
import { LinkDialog } from './LinkDialog'
import { linkMeta, linkPhrase } from './linkMeta'

/** This goal's links to goals in any group, phrased from this goal's side. */
export function Connections({ goal }: { goal: GoalDetail }) {
  const headingId = useId()
  const groups = useGroups()
  const remove = useDeleteLink(goal.id)
  const [linking, setLinking] = useState(false)
  const groupOf = (id: string) => groups.data?.find((g) => g.id === id)

  return (
    <section aria-labelledby={headingId}>
      <Card className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-3">
          <h2 id={headingId} className="text-sm font-medium text-fg-muted">
            Connections
            {goal.links.length > 0 && <span className="ml-2 tabular">{goal.links.length}</span>}
          </h2>
          <Button variant="secondary" size="sm" onClick={() => setLinking(true)}>
            <Link2 aria-hidden className="size-4" />
            Link a goal
          </Button>
        </div>
        {goal.links.length > 0 ? (
          <ul role="list" className="flex flex-col gap-1">
            {goal.links.map((link) => {
              const group = groupOf(link.goal.group_id)
              return (
                <li key={link.id} className="flex items-start gap-2 rounded-lg px-2 py-1.5 text-sm hover:bg-surface-2">
                  <span
                    aria-hidden
                    className="mt-1.5 size-2 shrink-0 rounded-full"
                    style={{ background: linkMeta(link.kind).color }}
                  />
                  <span className="min-w-0 flex-1">
                    <span className="text-fg-muted">{linkPhrase(link)} </span>
                    <Link to={`/goals/${link.goal.id}`} className="font-medium break-words hover:text-green-300">
                      {link.goal.title}
                    </Link>
                    {group && (
                      <span className="mt-0.5 flex items-center gap-1 text-xs text-fg-muted">
                        <span aria-hidden className={cn('size-1.5 rounded-full', groupSwatch[group.color as GroupColor])} />
                        {group.name}
                      </span>
                    )}
                  </span>
                  <button
                    type="button"
                    aria-label={`Remove link to ${link.goal.title}`}
                    disabled={remove.isPending}
                    onClick={() => remove.mutate(link.id)}
                    className="shrink-0 rounded p-1 text-fg-muted hover:text-red-300"
                  >
                    <Unlink aria-hidden className="size-3.5" />
                  </button>
                </li>
              )
            })}
          </ul>
        ) : (
          <p className="text-sm text-fg-muted">Connect this goal to related goals in any group.</p>
        )}
      </Card>
      <LinkDialog open={linking} goal={goal} onClose={() => setLinking(false)} />
    </section>
  )
}
