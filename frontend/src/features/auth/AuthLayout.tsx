import { Compass } from 'lucide-react'
import type { ReactNode } from 'react'
import { Link } from 'react-router'

export function AuthLayout({
  title,
  subtitle,
  children,
  footer,
}: {
  title: string
  subtitle: string
  children: ReactNode
  footer: ReactNode
}) {
  return (
    <main className="grid min-h-dvh place-items-center bg-bg px-4 py-10">
      <div className="w-full max-w-sm">
        <div className="mb-8 flex items-center gap-2.5">
          <span className="grid size-9 place-items-center rounded-lg bg-green-900 text-green-400">
            <Compass aria-hidden className="size-5" />
          </span>
          <span className="text-lg font-semibold tracking-tight">Wayfarer</span>
        </div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-1 text-sm text-fg-muted">{subtitle}</p>
        <div className="mt-6 rounded-[10px] border border-border bg-surface p-6">{children}</div>
        <p className="mt-5 text-center text-sm text-fg-muted">{footer}</p>
        <nav aria-label="Legal" className="mt-8 flex flex-wrap justify-center gap-x-4 gap-y-1 text-xs text-fg-muted">
          <Link to="/privacy" className="hover:text-fg">Privacy</Link>
          <Link to="/terms" className="hover:text-fg">Terms</Link>
          <Link to="/legal" className="hover:text-fg">Legal notice</Link>
        </nav>
      </div>
    </main>
  )
}
