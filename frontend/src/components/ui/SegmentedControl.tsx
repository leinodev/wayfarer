import type { ReactNode } from 'react'

import { cn } from '@/lib/cn'

export type SegmentOption<T extends string> = {
  value: T
  label: string
  /** Visual content; defaults to the label. The label stays the accessible name. */
  content?: ReactNode
}

/** A radio group styled as pills. Each option is a real radio input, so keyboard and
 * screen-reader behaviour come for free. */
export function SegmentedControl<T extends string>({
  name,
  legend,
  hideLegend = false,
  options,
  value,
  onChange,
  className,
  itemClassName,
}: {
  name: string
  legend: string
  hideLegend?: boolean
  options: SegmentOption<T>[]
  value: T
  onChange: (value: T) => void
  className?: string
  itemClassName?: string
}) {
  return (
    <fieldset className="flex flex-col gap-1.5">
      <legend className={cn('mb-1.5 text-sm font-medium', hideLegend && 'sr-only')}>{legend}</legend>
      <div className={cn('flex flex-wrap gap-1.5', className)}>
        {options.map((o) => (
          <label key={o.value} className="cursor-pointer">
            <input
              type="radio"
              name={name}
              value={o.value}
              checked={value === o.value}
              onChange={() => onChange(o.value)}
              className="peer sr-only"
            />
            {o.content ? (
              <span className="sr-only">{o.label}</span>
            ) : null}
            <span
              aria-hidden={o.content ? true : undefined}
              className={cn(
                'flex h-9 items-center gap-1.5 rounded-lg border border-border px-3 text-sm text-fg-muted transition-colors',
                'hover:border-border-strong hover:text-fg',
                'peer-checked:border-green-500/60 peer-checked:bg-green-900 peer-checked:text-fg',
                'peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-green-500/70',
                itemClassName,
              )}
            >
              {o.content ?? o.label}
            </span>
          </label>
        ))}
      </div>
    </fieldset>
  )
}
