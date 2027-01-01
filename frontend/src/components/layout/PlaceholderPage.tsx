import { Hammer } from 'lucide-react'

import { EmptyState } from '@/components/ui/EmptyState'

/** Stand-in for pages that later phases of the plan fill in. */
export function PlaceholderPage({ title }: { title: string }) {
  return (
    <section className="flex flex-col gap-6">
      <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
      <EmptyState icon={Hammer} title="Coming soon" description="This page is being built." />
    </section>
  )
}
