import { useId } from 'react'

import { cn } from '@/lib/cn'

const SCALE = [1, 2, 3, 4, 5] as const

/** Fill colour of a selected point. "positive": 5 is good (green). "negative": 5 is bad (red). */
const fill: Record<'positive' | 'negative', Record<number, string>> = {
  positive: { 1: 'bg-red-500', 2: 'bg-red-400', 3: 'bg-fg-faint', 4: 'bg-green-600', 5: 'bg-green-500' },
  negative: { 1: 'bg-green-500', 2: 'bg-green-600', 3: 'bg-fg-faint', 4: 'bg-red-400', 5: 'bg-red-500' },
}

/** A 1–5 rating built from native radios: arrow keys and screen readers work out of the box. */
export function Rating({
  label,
  value,
  onChange,
  tone = 'positive',
  lowLabel,
  highLabel,
  size = 'md',
}: {
  label: string
  value: number | null
  onChange: (value: number) => void
  tone?: 'positive' | 'negative'
  lowLabel: string
  highLabel: string
  /** "lg" gives 44 px chips for thumbs. */
  size?: 'md' | 'lg'
}) {
  const name = useId()
  return (
    <fieldset className="flex flex-col gap-1.5">
      <legend className="mb-1.5 text-sm font-medium">{label}</legend>
      <div className={cn('flex', size === 'lg' ? 'gap-2' : 'gap-1.5')}>
        {SCALE.map((n) => (
          <label key={n} className="cursor-pointer">
            <input
              type="radio"
              name={name}
              value={n}
              checked={value === n}
              onChange={() => onChange(n)}
              className="peer sr-only"
            />
            <span
              className={cn(
                'grid place-items-center rounded-full border border-border text-fg-muted transition-colors tabular',
                size === 'lg' ? 'size-11 text-sm' : 'size-8 text-xs',
                'hover:border-border-strong hover:text-fg',
                'peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-green-500/70',
                value === n && cn('border-transparent font-semibold text-bg', fill[tone][n]),
              )}
            >
              {n}
            </span>
          </label>
        ))}
      </div>
      <div className="flex justify-between text-[11px] text-fg-faint" aria-hidden>
        <span>{lowLabel}</span>
        <span>{highLabel}</span>
      </div>
    </fieldset>
  )
}
