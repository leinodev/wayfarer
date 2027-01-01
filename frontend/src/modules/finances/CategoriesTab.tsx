import { Pencil, Plus, Tags, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/Dialog'
import { EmptyState } from '@/components/ui/EmptyState'
import { Spinner } from '@/components/ui/Spinner'
import { groupSwatch, type GroupColor } from '@/features/groups/groupColors'
import { cn } from '@/lib/cn'

import { useCategories, useDeleteCategory, type FinCategory } from './api'
import { CategoryDialog } from './CategoryDialog'

const SCOPE = { both: 'Income and expenses', income: 'Income', expense: 'Expenses' } as const

export function CategoriesTab() {
  const categories = useCategories()
  const remove = useDeleteCategory()
  const [creating, setCreating] = useState(false)
  const [editing, setEditing] = useState<string | null>(null)
  const [deleting, setDeleting] = useState<FinCategory | null>(null)

  return (
    <div className="flex flex-col gap-4">
      <div className="flex justify-end">
        <Button onClick={() => setCreating(true)}>
          <Plus aria-hidden className="size-4" />
          New category
        </Button>
      </div>
      {categories.isPending ? (
        <Spinner />
      ) : !categories.data?.length ? (
        <EmptyState
          icon={Tags}
          title="No categories yet"
          description="Categories group items and can add their own fields, like a landlord or a contract end date."
        />
      ) : (
        <ul className="flex flex-col gap-2">
          {categories.data.map((c) => (
            <li key={c.id} aria-label={c.name} className="flex flex-wrap items-center gap-3 rounded-[10px] border border-border bg-surface px-4 py-3">
              <span aria-hidden className={cn('size-2.5 rounded-full', groupSwatch[c.color as GroupColor])} />
              <span className="font-medium">{c.name}</span>
              <span className="text-xs text-fg-muted">{SCOPE[c.applies_to]}</span>
              <span className="text-xs text-fg-muted">{c.item_count === 1 ? '1 item' : `${c.item_count} items`}</span>
              <span className="flex flex-wrap gap-1">
                {c.fields.map((f) => (
                  <span key={f.id} className="rounded-full border border-border px-2 py-0.5 text-xs text-fg-muted">
                    {f.label}
                  </span>
                ))}
              </span>
              <span className="ml-auto flex gap-1">
                <Button size="sm" variant="ghost" aria-label={`Edit ${c.name}`} onClick={() => setEditing(c.id)}>
                  <Pencil aria-hidden className="size-3.5" />
                </Button>
                <Button size="sm" variant="ghost" aria-label={`Delete category ${c.name}`} onClick={() => setDeleting(c)}>
                  <Trash2 aria-hidden className="size-3.5" />
                </Button>
              </span>
            </li>
          ))}
        </ul>
      )}
      <CategoryDialog open={creating} onClose={() => setCreating(false)} />
      {editing && <CategoryDialog key={editing} open categoryId={editing} onClose={() => setEditing(null)} />}
      <ConfirmDialog
        open={deleting !== null}
        onClose={() => setDeleting(null)}
        onConfirm={() => deleting && remove.mutate(deleting.id, { onSuccess: () => setDeleting(null) })}
        title={`Delete ${deleting?.name ?? 'category'}?`}
        description="Items keep everything else, but lose this category and its field values."
        pending={remove.isPending}
      />
    </div>
  )
}
