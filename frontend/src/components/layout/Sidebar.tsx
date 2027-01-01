import {
  BarChart3,
  CalendarCheck,
  CalendarDays,
  Compass,
  Lightbulb,
  ListChecks,
  LogOut,
  MessageSquare,
  MoreHorizontal,
  Network,
  NotebookText,
  Settings,
  Sun,
  type LucideIcon,
} from 'lucide-react'
import { useEffect, useId, useRef, useState } from 'react'
import { NavLink, useLocation } from 'react-router'

import { LegalLinks } from '@/features/legal/LegalLinks'
import { useMeta } from '@/features/legal/useMeta'
import { cn } from '@/lib/cn'
import { useModules } from '@/modules/useModules'

/** "Send feedback" during the beta, wherever the operator collects it (FEEDBACK_URL). */
function FeedbackLink({ className }: { className: string }) {
  const url = useMeta().data?.feedback_url
  if (!url) return null
  const external = !url.startsWith('mailto:')
  return (
    <a href={url} className={className} {...(external ? { target: '_blank', rel: 'noreferrer' } : {})}>
      <MessageSquare aria-hidden className="size-4" />
      Send feedback
    </a>
  )
}

/** `primary` items sit in the mobile bottom bar; the rest live under "More". */
type NavItem = { to: string; label: string; icon: LucideIcon; primary?: boolean }

const NAV_ITEMS: NavItem[] = [
  { to: '/today', label: 'Today', icon: Sun, primary: true },
  { to: '/goals', label: 'Goals', icon: ListChecks, primary: true },
  { to: '/calendar', label: 'Calendar', icon: CalendarDays, primary: true },
  { to: '/graph', label: 'Graph', icon: Network, primary: true },
  { to: '/artefacts', label: 'Artefacts', icon: NotebookText },
  { to: '/checkin', label: 'Check-in', icon: CalendarCheck },
  { to: '/insights', label: 'Insights', icon: Lightbulb },
  { to: '/dashboard', label: 'Dashboard', icon: BarChart3 },
]

/** Core destinations plus one per enabled module (modules never go in the mobile bar). */
function useNavItems(): NavItem[] {
  const modules = useModules()
  return [...NAV_ITEMS, ...modules.map((m) => ({ to: m.path, label: m.label, icon: m.icon }))]
}

export function Sidebar({
  displayName,
  onSignOut,
  signingOut,
}: {
  displayName?: string
  onSignOut: () => void
  signingOut: boolean
}) {
  const items = useNavItems()
  return (
    <aside className="sticky top-0 hidden h-dvh w-60 shrink-0 flex-col border-r border-border bg-surface px-3 py-5 md:flex">
      <div className="mb-8 flex items-center gap-2.5 px-2">
        <span className="grid size-8 place-items-center rounded-lg bg-green-900 text-green-400">
          <Compass aria-hidden className="size-4.5" />
        </span>
        <span className="font-semibold tracking-tight">Wayfarer</span>
      </div>
      <nav aria-label="Main" className="flex flex-col gap-0.5">
        {items.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              cn(
                'flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors',
                isActive
                  ? 'bg-surface-3 font-medium text-fg'
                  : 'text-fg-muted hover:bg-surface-2 hover:text-fg',
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon aria-hidden className={cn('size-4', isActive && 'text-green-400')} />
                {label}
              </>
            )}
          </NavLink>
        ))}
      </nav>
      <NavLink
        to="/settings"
        className={({ isActive }) =>
          cn(
            'mt-auto flex items-center gap-3 rounded-lg px-3 py-2 text-sm transition-colors',
            isActive ? 'bg-surface-3 font-medium text-fg' : 'text-fg-muted hover:bg-surface-2 hover:text-fg',
          )
        }
      >
        <Settings aria-hidden className="size-4" />
        Settings
      </NavLink>
      <FeedbackLink className="flex items-center gap-3 rounded-lg px-3 py-2 text-sm text-fg-muted transition-colors hover:bg-surface-2 hover:text-fg" />
      <LegalLinks
        className="pt-1 pb-3"
        itemClassName="flex items-center gap-3 rounded-lg px-3 py-1.5 text-xs text-fg-faint hover:bg-surface-2 hover:text-fg"
      />
      <div className="flex items-center justify-between gap-2 border-t border-border px-2 pt-4">
        <span className="truncate text-sm text-fg-muted">{displayName}</span>
        <button
          type="button"
          onClick={onSignOut}
          disabled={signingOut}
          className="rounded-md p-1.5 text-fg-muted hover:bg-surface-2 hover:text-fg"
        >
          <LogOut aria-hidden className="size-4" />
          <span className="sr-only">Sign out</span>
        </button>
      </div>
    </aside>
  )
}

const barLink = ({ isActive }: { isActive: boolean }) =>
  cn('flex flex-col items-center gap-1 py-2 text-[11px]', isActive ? 'text-green-400' : 'text-fg-muted')

const sheetItem = 'flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm'

export function BottomNav({ onSignOut, signingOut }: { onSignOut: () => void; signingOut: boolean }) {
  const { pathname } = useLocation()
  // The sheet remembers the page it was opened on, so navigating anywhere closes it.
  const [openOn, setOpenOn] = useState<string | null>(null)
  const open = openOn === pathname
  const setOpen = (next: boolean) => setOpenOn(next ? pathname : null)
  const sheetId = useId()
  const nav = useRef<HTMLElement>(null)
  const items = useNavItems()
  const secondary = items.filter((i) => !i.primary)
  const moreActive = [...secondary.map((i) => i.to), '/settings'].some((to) => pathname.startsWith(to))
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpenOn(null)
    const onPointer = (e: PointerEvent) => {
      if (!nav.current?.contains(e.target as Node)) setOpenOn(null)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', onPointer)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', onPointer)
    }
  }, [open])

  return (
    <nav
      ref={nav}
      aria-label="Main"
      className="fixed inset-x-0 bottom-0 z-20 border-t border-border bg-surface pb-[env(safe-area-inset-bottom)] md:hidden"
    >
      {open && (
        <div
          id={sheetId}
          className="absolute inset-x-2 bottom-full mb-2 flex flex-col gap-0.5 rounded-xl border border-border bg-surface p-1.5 shadow-2xl"
        >
          {secondary.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm',
                  isActive ? 'bg-surface-3 text-fg' : 'text-fg-muted hover:bg-surface-2',
                )
              }
            >
              <Icon aria-hidden className="size-4" />
              {label}
            </NavLink>
          ))}
          <div className="mt-1 flex flex-col gap-0.5 border-t border-border pt-1">
            <NavLink
              to="/settings"
              className={({ isActive }) =>
                cn(sheetItem, isActive ? 'bg-surface-3 text-fg' : 'text-fg-muted hover:bg-surface-2')
              }
            >
              <Settings aria-hidden className="size-4" />
              Settings
            </NavLink>
            <FeedbackLink className={cn(sheetItem, 'text-fg-muted hover:bg-surface-2')} />
            <button
              type="button"
              onClick={onSignOut}
              disabled={signingOut}
              className={cn(sheetItem, 'text-fg-muted hover:bg-surface-2')}
            >
              <LogOut aria-hidden className="size-4" />
              Sign out
            </button>
          </div>
          <LegalLinks
            className="mt-1 border-t border-border pt-1"
            itemClassName={cn(sheetItem, 'text-fg-muted hover:bg-surface-2')}
          />
        </div>
      )}
      <div className="grid grid-cols-5">
        {NAV_ITEMS.filter((i) => i.primary).map(({ to, label, icon: Icon }) => (
          <NavLink key={to} to={to} className={barLink}>
            <Icon aria-hidden className="size-5" />
            {label}
          </NavLink>
        ))}
        <button
          type="button"
          aria-expanded={open}
          aria-controls={sheetId}
          onClick={() => setOpen(!open)}
          className={barLink({ isActive: open || moreActive })}
        >
          <MoreHorizontal aria-hidden className="size-5" />
          More
        </button>
      </div>
    </nav>
  )
}
