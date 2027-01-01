import { cn } from '@/lib/cn'

export function Spinner({ label = 'Loading…', className }: { label?: string; className?: string }) {
  return (
    <span role="status" className={cn('inline-flex items-center gap-2 text-fg-muted', className)}>
      <span
        aria-hidden
        className="size-4 animate-spin rounded-full border-2 border-border-strong border-t-green-500 motion-reduce:animate-none"
      />
      <span className="sr-only">{label}</span>
    </span>
  )
}

export function FullPageSpinner() {
  return (
    <div className="grid min-h-dvh place-items-center bg-bg">
      <Spinner />
    </div>
  )
}
