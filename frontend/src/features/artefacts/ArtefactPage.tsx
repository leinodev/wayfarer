import { ArrowLeft, ChevronRight, Pencil, SearchX, Trash2 } from 'lucide-react'
import { lazy, Suspense, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'

import { ApiError, errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/Dialog'
import { controlClass } from '@/components/ui/Field'
import { EmptyState } from '@/components/ui/EmptyState'
import { Spinner } from '@/components/ui/Spinner'
import { useGoals } from '@/features/goals/api'
import { useGroups } from '@/features/groups/api'
import { groupSwatch, type GroupColor } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'

import { useArtefact, useDeleteArtefact, useUpdateArtefact, type Artefact } from './api'
import { ArtefactEditor } from './ArtefactEditor'
import { ArtefactLinks } from './ArtefactLinks'
import { NewArtefactDialog } from './NewArtefactDialog'

// The graph pulls in d3; load it only when an artefact page shows one.
const LocalGraph = lazy(() => import('@/features/graph/LocalGraph').then((m) => ({ default: m.LocalGraph })))

export function ArtefactPage() {
  const { artefactId = '' } = useParams()
  const artefact = useArtefact(artefactId)

  if (artefact.isPending) return <Spinner />
  if (artefact.isError) {
    const missing = artefact.error instanceof ApiError && artefact.error.status === 404
    return (
      <EmptyState
        icon={SearchX}
        title={missing ? 'Artefact not found' : "Couldn't load this artefact"}
        description={missing ? 'It may have been deleted.' : 'Please try again in a moment.'}
        action={
          <Link to="/artefacts" className="text-sm font-medium text-green-400 hover:text-green-300">
            Back to artefacts
          </Link>
        }
      />
    )
  }
  // Keyed so a different artefact starts with a fresh editor draft.
  return <ArtefactView key={artefact.data.id} artefact={artefact.data} />
}

function ArtefactView({ artefact }: { artefact: Artefact }) {
  const navigate = useNavigate()
  const remove = useDeleteArtefact(artefact.id)
  const [confirming, setConfirming] = useState(false)
  const [linkTitle, setLinkTitle] = useState<string | null>(null)
  const [hint, setHint] = useState<string | null>(null)
  const files = artefact.files.filter((f) => f.status === 'ready').length
  const goal = artefact.goal

  return (
    <article className="flex flex-col gap-6">
      <div className="flex flex-col gap-3">
        <Link
          to={goal ? `/goals/${goal.id}` : '/artefacts'}
          className="flex items-center gap-1.5 self-start text-sm text-fg-muted hover:text-fg"
        >
          <ArrowLeft aria-hidden className="size-4" />
          {goal ? goal.title : 'Artefacts'}
        </Link>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0 flex-1">
            <Breadcrumb artefact={artefact} />
            <TitleEditor artefact={artefact} />
          </div>
          <Button variant="ghost" aria-label="Delete artefact" onClick={() => setConfirming(true)}>
            <Trash2 aria-hidden className="size-4" />
          </Button>
        </div>
      </div>

      <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
        <div className="flex min-w-0 flex-col gap-4">
          {hint && (
            <p role="status" className="text-sm text-amber-400">
              {hint}
            </p>
          )}
          <ArtefactEditor
            artefact={artefact}
            onCreateFromLink={(title) => {
              if (goal) setLinkTitle(title)
              else setHint('Attach this artefact to a goal to create the artefacts it links to.')
            }}
          />
        </div>
        <div className="flex flex-col gap-4">
          <ArtefactLinks artefact={artefact} />
          <Suspense fallback={null}>
            <LocalGraph focusId={artefact.id} mode="artefact" />
          </Suspense>
        </div>
      </div>

      {goal && (
        <NewArtefactDialog
          open={linkTitle !== null}
          onClose={() => setLinkTitle(null)}
          goal={goal}
          initialTitle={linkTitle ?? undefined}
        />
      )}
      <ConfirmDialog
        open={confirming}
        title="Delete this artefact?"
        description={`Deletes the artefact${files > 0 ? ` and its ${files} file${files === 1 ? '' : 's'}` : ''}. Links to it become unresolved.`}
        pending={remove.isPending}
        onClose={() => setConfirming(false)}
        onConfirm={() =>
          remove.mutate(undefined, {
            onSuccess: () => navigate(goal ? `/goals/${goal.id}` : '/artefacts', { replace: true }),
          })
        }
      />
    </article>
  )
}

function Breadcrumb({ artefact }: { artefact: Artefact }) {
  const groups = useGroups()
  const goal = artefact.goal
  const group = goal ? groups.data?.find((g) => g.id === goal.group_id) : undefined
  return (
    <nav aria-label="Breadcrumb" className="mb-2">
      <ol className="flex flex-wrap items-center gap-1 text-sm text-fg-muted">
        {goal ? (
          <>
            {group && (
              <li>
                <Link to={`/goals?group=${group.id}`} className="flex items-center gap-2 hover:text-fg">
                  <span aria-hidden className={cn('size-2 rounded-full', groupSwatch[group.color as GroupColor])} />
                  {group.name}
                </Link>
              </li>
            )}
            <li className="flex items-center gap-1">
              {group && <ChevronRight aria-hidden className="size-3.5 text-fg-faint" />}
              <Link to={`/goals/${goal.id}`} className="hover:text-fg">
                {goal.title}
              </Link>
            </li>
          </>
        ) : (
          <li className="flex flex-wrap items-center gap-2">
            <span>Unattached</span>
            <AttachSelect artefactId={artefact.id} />
          </li>
        )}
      </ol>
    </nav>
  )
}

function AttachSelect({ artefactId }: { artefactId: string }) {
  const goals = useGoals({})
  const update = useUpdateArtefact(artefactId)
  return (
    <select
      aria-label="Attach to goal"
      value=""
      disabled={update.isPending}
      onChange={(e) => e.target.value && update.mutate({ goal_id: e.target.value })}
      className={cn(controlClass, 'h-8 w-auto py-0 text-xs')}
    >
      <option value="">Attach to goal…</option>
      {goals.data?.map((g) => (
        <option key={g.id} value={g.id}>
          {g.title}
        </option>
      ))}
    </select>
  )
}

function TitleEditor({ artefact }: { artefact: Artefact }) {
  const update = useUpdateArtefact(artefact.id)
  const [draft, setDraft] = useState<string | null>(null)
  const error = update.error ? (fieldErrors(update.error).title ?? errorMessage(update.error)) : null

  if (draft === null) {
    return (
      <div className="flex items-center gap-2">
        <h1 className="text-2xl font-semibold tracking-tight break-words">{artefact.title}</h1>
        <button
          type="button"
          aria-label="Edit title"
          onClick={() => {
            update.reset()
            setDraft(artefact.title)
          }}
          className="rounded-md p-1 text-fg-muted hover:bg-surface-2 hover:text-fg"
        >
          <Pencil aria-hidden className="size-4" />
        </button>
      </div>
    )
  }

  const commit = () => {
    const title = draft.trim()
    if (!title || title === artefact.title) return setDraft(null)
    update.mutate({ title }, { onSuccess: () => setDraft(null) })
  }

  return (
    <div className="flex flex-col gap-1">
      <input
        aria-label="Title"
        // eslint-disable-next-line jsx-a11y/no-autofocus -- the user just asked to edit it
        autoFocus
        value={draft}
        maxLength={120}
        aria-invalid={error ? true : undefined}
        onChange={(e) => setDraft(e.target.value)}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault()
            commit()
          } else if (e.key === 'Escape') {
            setDraft(null)
          }
        }}
        onBlur={() => !update.isPending && !error && commit()}
        className={cn(controlClass, 'h-11 text-xl font-semibold')}
      />
      {error && <p className="text-xs text-red-300">{error}</p>}
    </div>
  )
}
