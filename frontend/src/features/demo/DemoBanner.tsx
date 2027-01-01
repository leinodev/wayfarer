import { Sparkles } from 'lucide-react'
import { useId } from 'react'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'

import { useCreateDemo, useDemo, useRemoveDemo } from './api'

/** Shown while the sample topic exists, so nobody mistakes it for their own data. */
export function DemoBanner() {
  const demo = useDemo()
  const remove = useRemoveDemo()
  const id = useId()
  if (!demo.data?.active) return null
  return (
    <section
      aria-labelledby={id}
      className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface px-4 py-3 text-sm"
    >
      <Sparkles aria-hidden className="size-4 text-green-400" />
      <h2 id={id} className="sr-only">
        Sample data
      </h2>
      <p className="flex-1">
        You're exploring <strong>sample data</strong>: a made-up topic with 90 days of history. Your own goals
        stay separate.
      </p>
      {remove.isError && <p role="alert" className="text-red-300">{errorMessage(remove.error)}</p>}
      <Button size="sm" variant="secondary" loading={remove.isPending} onClick={() => remove.mutate()}>
        Remove sample data
      </Button>
    </section>
  )
}

/** For empty states: fill the app with sample data in one click. */
export function SampleDataButton() {
  const create = useCreateDemo()
  return (
    <Button size="sm" variant="secondary" loading={create.isPending} onClick={() => create.mutate()}>
      Explore with sample data
    </Button>
  )
}
