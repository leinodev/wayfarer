import { formatDistanceToNow } from 'date-fns'
import { NotebookText, Paperclip, Search } from 'lucide-react'
import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router'

import { controlClass } from '@/components/ui/Field'
import { EmptyState } from '@/components/ui/EmptyState'
import { Spinner } from '@/components/ui/Spinner'
import { useGroups } from '@/features/groups/api'
import { groupSwatch, type GroupColor } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'
import { useDebounced } from '@/lib/useDebounced'

import { useArtefacts } from './api'

export function ArtefactsPage() {
  const [params, setParams] = useSearchParams()
  const [query, setQuery] = useState(params.get('q') ?? '')
  const q = useDebounced(query.trim(), 250)
  const unattached = params.get('unattached') === '1'
  const artefacts = useArtefacts({ q: q || undefined, unattached })
  const groups = useGroups()
  const colorOf = new Map(groups.data?.map((g) => [g.id, g.color as GroupColor]))

  useEffect(() => {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        if (q) next.set('q', q)
        else next.delete('q')
        return next
      },
      { replace: true },
    )
  }, [q, setParams])

  const filtering = q !== '' || unattached
  const items = artefacts.data ?? []

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-col gap-1">
        <h1 className="text-2xl font-semibold tracking-tight">Artefacts</h1>
        <p className="text-sm text-fg-muted">Notes, plans and files kept on your goals.</p>
      </header>

      <div className="flex flex-wrap items-center gap-3">
        <div className="relative min-w-0 flex-1 sm:max-w-sm">
          <Search aria-hidden className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-fg-faint" />
          <input
            type="search"
            aria-label="Search artefacts"
            placeholder="Search titles and text…"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            className={cn(controlClass, 'pl-9')}
          />
        </div>
        <label className="flex items-center gap-2 text-sm text-fg-muted">
          <input
            type="checkbox"
            checked={unattached}
            onChange={(e) =>
              setParams(
                (prev) => {
                  const next = new URLSearchParams(prev)
                  if (e.target.checked) next.set('unattached', '1')
                  else next.delete('unattached')
                  return next
                },
                { replace: true },
              )
            }
            className="accent-green-500"
          />
          Unattached only
        </label>
      </div>

      {artefacts.isPending ? (
        <Spinner />
      ) : artefacts.isError ? (
        <p role="alert" className="text-sm text-red-300">
          Couldn't load artefacts. Please try again in a moment.
        </p>
      ) : items.length === 0 ? (
        filtering ? (
          <EmptyState icon={Search} title="No artefacts match" description="Try another search or clear the filter." />
        ) : (
          <EmptyState
            icon={NotebookText}
            title="No artefacts yet"
            description="Artefacts live on goals. Open a goal and add one."
            action={
              <Link to="/goals" className="text-sm font-medium text-green-400 hover:text-green-300">
                Go to goals
              </Link>
            }
          />
        )
      ) : (
        <ul role="list" className="flex flex-col gap-2">
          {items.map((a) => {
            const color = a.goal ? colorOf.get(a.goal.group_id) : undefined
            return (
              <li key={a.id} className="rounded-xl border border-border bg-surface p-4">
                <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
                  <Link to={`/artefacts/${a.id}`} className="font-medium hover:text-green-300">
                    {a.title}
                  </Link>
                  <span className="text-xs text-fg-faint">
                    {formatDistanceToNow(new Date(a.updated_at), { addSuffix: true })}
                  </span>
                </div>
                <div className="mt-1 flex flex-wrap items-center gap-3 text-xs text-fg-muted">
                  {a.goal ? (
                    <span className="flex items-center gap-1.5">
                      <span aria-hidden className={cn('size-2 rounded-full', color ? groupSwatch[color] : 'bg-slate')} />
                      {a.goal.title}
                    </span>
                  ) : (
                    <span>Unattached</span>
                  )}
                  {a.file_count > 0 && (
                    <span className="flex items-center gap-1">
                      <Paperclip aria-hidden className="size-3" />
                      {a.file_count === 1 ? '1 file' : `${a.file_count} files`}
                    </span>
                  )}
                </div>
                {a.excerpt && <p className="mt-2 line-clamp-2 text-sm text-fg-muted">{a.excerpt}</p>}
              </li>
            )
          })}
        </ul>
      )}
    </div>
  )
}
