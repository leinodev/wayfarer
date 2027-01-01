import { Building2, ChevronDown, CodeXml, FileText, Scale, Server, ShieldCheck } from 'lucide-react'
import { useId, useState } from 'react'
import { NavLink, useLocation } from 'react-router'

import { cn } from '@/lib/cn'

import { useMeta } from './useMeta'

const LEGAL_PATHS = ['/privacy', '/terms', '/legal', '/subprocessors', '/licences']

/**
 * A "Legal" drop-down: the legal pages, "Source code" (the AGPL offer, hidden when the server has
 * none) and "Licences". Closed by default; open on a legal page so the current one shows.
 */
export function LegalLinks({ className, itemClassName }: { className?: string; itemClassName?: string }) {
  const sourceUrl = useMeta().data?.source_url
  const { pathname } = useLocation()
  const [open, setOpen] = useState(() => LEGAL_PATHS.includes(pathname))
  const listId = useId()
  return (
    <div className={cn('flex flex-col gap-0.5', className)}>
      <button
        type="button"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((o) => !o)}
        className={cn(itemClassName, 'w-full text-left')}
      >
        <Scale aria-hidden className="size-4" />
        Legal
        <ChevronDown aria-hidden className={cn('ml-auto size-3.5 transition-transform', open && 'rotate-180')} />
      </button>
      {open && (
        <div id={listId} className="ml-5 flex flex-col gap-0.5 border-l border-border pl-1.5">
          {sourceUrl && (
            <a href={sourceUrl} target="_blank" rel="noopener noreferrer" className={itemClassName}>
              <CodeXml aria-hidden className="size-4" />
              Source code
              <span className="sr-only"> (opens in a new tab)</span>
            </a>
          )}
          <NavLink to="/privacy" className={itemClassName}>
            <ShieldCheck aria-hidden className="size-4" />
            Privacy
          </NavLink>
          <NavLink to="/terms" className={itemClassName}>
            <FileText aria-hidden className="size-4" />
            Terms
          </NavLink>
          <NavLink to="/legal" className={itemClassName}>
            <Building2 aria-hidden className="size-4" />
            Legal notice
          </NavLink>
          <NavLink to="/subprocessors" className={itemClassName}>
            <Server aria-hidden className="size-4" />
            Subprocessors
          </NavLink>
          <NavLink to="/licences" className={itemClassName}>
            <Scale aria-hidden className="size-4" />
            Licences
          </NavLink>
        </div>
      )}
    </div>
  )
}
