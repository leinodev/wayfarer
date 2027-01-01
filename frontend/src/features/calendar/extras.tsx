import { Link } from 'react-router'

import { cn } from '@/lib/cn'
import type { CalendarExtra } from '@/modules/types'

import { extraClass, STATUS_LABEL } from './extrasModel'

/** A compact, non-interactive mark for month and week cells. */
export function ExtraChip({ extra }: { extra: CalendarExtra }) {
  const status = extra.status ? ` (${STATUS_LABEL[extra.status]})` : ''
  return (
    <span title={`${extra.label}${extra.detail ? ` · ${extra.detail}` : ''}${status}`} className={extraClass(extra)}>
      {extra.label}
    </span>
  )
}

/** A full row for the day view: name (linked when the module gave a link), detail and status. */
export function ExtraRow({ extra }: { extra: CalendarExtra }) {
  return (
    <li className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm">
      {extra.href ? (
        <Link to={extra.href} className={cn(extraClass(extra), 'font-medium hover:underline')}>
          {extra.label}
        </Link>
      ) : (
        <span className={cn(extraClass(extra), 'font-medium')}>{extra.label}</span>
      )}
      {extra.detail && <span className="text-fg-muted tabular">{extra.detail}</span>}
      {extra.status && (
        <span className="ml-auto rounded-full border border-border px-2 py-0.5 text-xs text-fg-muted">
          {STATUS_LABEL[extra.status]}
        </span>
      )}
    </li>
  )
}
