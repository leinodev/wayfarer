import {
  useId,
  type InputHTMLAttributes,
  type ReactNode,
  type Ref,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
} from 'react'

import { cn } from '@/lib/cn'

export const controlClass =
  'h-10 w-full rounded-lg border border-border bg-surface-2 px-3 text-sm text-fg placeholder:text-fg-faint hover:border-border-strong aria-invalid:border-red-500/70'

type ShellProps = { label: string; error?: string; hint?: ReactNode; id?: string }

/** Label + control + hint/error wiring shared by every field type. */
function useFieldIds(id?: string, error?: string, hint?: ReactNode) {
  const autoId = useId()
  const controlId = id ?? autoId
  const errorId = `${controlId}-error`
  const hintId = `${controlId}-hint`
  const describedBy = [error && errorId, hint && !error && hintId].filter(Boolean).join(' ') || undefined
  return { controlId, errorId, hintId, describedBy }
}

function FieldShell({
  label,
  error,
  hint,
  ids,
  children,
}: ShellProps & { ids: ReturnType<typeof useFieldIds>; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={ids.controlId} className="text-sm font-medium text-fg">
        {label}
      </label>
      {children}
      {hint && !error && (
        <p id={ids.hintId} className="text-xs text-fg-muted">
          {hint}
        </p>
      )}
      {error && (
        <p id={ids.errorId} className="text-xs text-red-300">
          {error}
        </p>
      )}
    </div>
  )
}

export function TextField({
  label,
  error,
  hint,
  id,
  className,
  ref,
  ...props
}: ShellProps & InputHTMLAttributes<HTMLInputElement> & { ref?: Ref<HTMLInputElement> }) {
  const ids = useFieldIds(id, error, hint)
  return (
    <FieldShell label={label} error={error} hint={hint} ids={ids}>
      <input
        ref={ref}
        id={ids.controlId}
        aria-invalid={error ? true : undefined}
        aria-describedby={ids.describedBy}
        className={cn(controlClass, className)}
        {...props}
      />
    </FieldShell>
  )
}

export function SelectField({
  label,
  error,
  hint,
  id,
  className,
  ref,
  children,
  ...props
}: ShellProps & SelectHTMLAttributes<HTMLSelectElement> & { ref?: Ref<HTMLSelectElement> }) {
  const ids = useFieldIds(id, error, hint)
  return (
    <FieldShell label={label} error={error} hint={hint} ids={ids}>
      <select
        ref={ref}
        id={ids.controlId}
        aria-invalid={error ? true : undefined}
        aria-describedby={ids.describedBy}
        className={cn(controlClass, 'pr-8', className)}
        {...props}
      >
        {children}
      </select>
    </FieldShell>
  )
}

export function TextareaField({
  label,
  error,
  hint,
  id,
  className,
  ref,
  ...props
}: ShellProps & TextareaHTMLAttributes<HTMLTextAreaElement> & { ref?: Ref<HTMLTextAreaElement> }) {
  const ids = useFieldIds(id, error, hint)
  return (
    <FieldShell label={label} error={error} hint={hint} ids={ids}>
      <textarea
        ref={ref}
        id={ids.controlId}
        rows={3}
        aria-invalid={error ? true : undefined}
        aria-describedby={ids.describedBy}
        className={cn(controlClass, 'h-auto py-2 leading-relaxed', className)}
        {...props}
      />
    </FieldShell>
  )
}

export function FormError({ message }: { message?: string | null }) {
  if (!message) return null
  return (
    <p
      role="alert"
      className="rounded-lg border border-red-500/40 bg-red-900 px-3 py-2 text-sm text-red-300"
    >
      {message}
    </p>
  )
}
