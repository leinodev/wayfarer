import { useId, type ReactNode } from 'react'

import { Card } from '@/components/ui/Card'

/** A labelled region of the Settings page. */
export function SettingsSection({
  title,
  description,
  children,
}: {
  title: string
  description?: string
  children: ReactNode
}) {
  const id = useId()
  return (
    <Card role="region" aria-labelledby={id} className="flex flex-col gap-4">
      <div>
        <h2 id={id} className="font-semibold">
          {title}
        </h2>
        {description && <p className="mt-0.5 text-sm text-fg-muted">{description}</p>}
      </div>
      {children}
    </Card>
  )
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <p role="status" className="text-sm text-green-300">
      {children}
    </p>
  )
}
