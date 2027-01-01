import { useId, type ReactNode } from 'react'

import { cn } from '@/lib/cn'

/** A chart in a card: a <figure> whose caption names the chart and says how to read it. */
export function ChartCard({
  title,
  info,
  children,
  className,
  action,
}: {
  title: string
  info?: string
  children: ReactNode
  className?: string
  action?: ReactNode
}) {
  const titleId = useId()
  return (
    <figure
      aria-labelledby={titleId}
      className={cn('flex min-w-0 flex-col gap-4 rounded-[10px] border border-border bg-surface p-5', className)}
    >
      <figcaption className="flex items-start justify-between gap-3">
        <div>
          <h3 id={titleId} className="text-sm font-medium">
            {title}
          </h3>
          {info && <p className="mt-0.5 text-xs text-fg-muted">{info}</p>}
        </div>
        {action}
      </figcaption>
      {children}
    </figure>
  )
}

export function ChartEmpty({ children }: { children: ReactNode }) {
  return <p className="grid min-h-24 place-items-center text-center text-sm text-fg-muted">{children}</p>
}
