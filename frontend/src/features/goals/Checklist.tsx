import { Plus, X } from 'lucide-react'
import { useState, type FormEvent } from 'react'

import { Button } from '@/components/ui/Button'
import { controlClass } from '@/components/ui/Field'
import { cn } from '@/lib/cn'

import { useAddStep, useDeleteStep, useUpdateStep, type Step } from './api'

export function Checklist({ goalId, steps }: { goalId: string; steps: Step[] }) {
  const add = useAddStep(goalId)
  const update = useUpdateStep(goalId)
  const remove = useDeleteStep(goalId)
  const [title, setTitle] = useState('')

  const submit = (e: FormEvent) => {
    e.preventDefault()
    const clean = title.trim()
    if (!clean) return
    add.mutate(clean, { onSuccess: () => setTitle('') })
  }

  return (
    <div className="flex flex-col gap-3">
      {steps.length > 0 && (
        <ul className="flex flex-col gap-1">
          {steps.map((step) => (
            <li
              key={step.id}
              className="group flex items-center justify-between gap-2 rounded-lg px-2 py-1.5 hover:bg-surface-2"
            >
              <label className="flex min-w-0 flex-1 cursor-pointer items-center gap-3 text-sm">
                <input
                  type="checkbox"
                  checked={step.done}
                  onChange={() => update.mutate({ stepId: step.id, done: !step.done })}
                  className="size-4 shrink-0 accent-green-500"
                />
                <span className={cn('truncate', step.done && 'text-fg-muted line-through')}>
                  {step.title}
                </span>
              </label>
              <button
                type="button"
                aria-label={`Delete step ${step.title}`}
                onClick={() => remove.mutate(step.id)}
                className="rounded p-1 text-fg-faint opacity-0 group-hover:opacity-100 hover:text-red-300 focus-visible:opacity-100"
              >
                <X aria-hidden className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}
      <form onSubmit={submit} className="flex gap-2">
        <input
          aria-label="New step"
          placeholder="Add a step"
          value={title}
          onChange={(e) => setTitle(e.target.value)}
          className={controlClass}
        />
        <Button type="submit" variant="secondary" loading={add.isPending}>
          <Plus aria-hidden className="size-4" />
          Add
        </Button>
      </form>
    </div>
  )
}
