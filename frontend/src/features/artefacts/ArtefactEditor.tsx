import { useQueryClient } from '@tanstack/react-query'
import { Bold, Brackets, Code, Heading2, ImageUp, Italic, Link2, List, ListChecks } from 'lucide-react'
import { useEffect, useEffectEvent, useLayoutEffect, useRef, useState, type ComponentType, type ReactNode } from 'react'
import { useBlocker } from 'react-router'

import { Button } from '@/components/ui/Button'
import { ConfirmDialog } from '@/components/ui/Dialog'
import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { cn } from '@/lib/cn'

import { invalidateArtefactViews, uploadFile, useUpdateArtefact, type Artefact } from './api'
import { ArtefactFiles } from './ArtefactFiles'
import { fileMarkdown } from './fileMarkdown'
import { LinkPicker } from './LinkPicker'
import { Markdown } from './Markdown'

type Mode = 'write' | 'preview' | 'split'
type Selection = { value: string; start: number; end: number }
type Edit = (sel: Selection) => Selection

const isWide = () => typeof window.matchMedia === 'function' && window.matchMedia('(min-width: 1024px)').matches

/** Surround the selection; with nothing selected the caret lands between the markers. */
const wrap =
  (before: string, after = before): Edit =>
  ({ value, start, end }) => ({
    value: value.slice(0, start) + before + value.slice(start, end) + after + value.slice(end),
    start: start + before.length,
    end: end + before.length,
  })

/** Prefix every line the selection touches. */
const prefixLines =
  (prefix: string): Edit =>
  ({ value, start, end }) => {
    const from = value.lastIndexOf('\n', start - 1) + 1
    const lines = value.slice(from, end).split('\n')
    const block = lines.map((l) => prefix + l).join('\n')
    return {
      value: value.slice(0, from) + block + value.slice(end),
      start: start + prefix.length,
      end: end + prefix.length * lines.length,
    }
  }

const insert =
  (text: string): Edit =>
  ({ value, start, end }) => ({
    value: value.slice(0, start) + text + value.slice(end),
    start: start + text.length,
    end: start + text.length,
  })

const code: Edit = (sel) =>
  sel.value.slice(sel.start, sel.end).includes('\n') ? wrap('```\n', '\n```')(sel) : wrap('`')(sel)

const TOOLS: { label: string; icon: ComponentType<{ className?: string }>; edit: Edit }[] = [
  { label: 'Bold', icon: Bold, edit: wrap('**') },
  { label: 'Italic', icon: Italic, edit: wrap('_') },
  { label: 'Heading', icon: Heading2, edit: prefixLines('## ') },
  { label: 'Bulleted list', icon: List, edit: prefixLines('- ') },
  { label: 'Task', icon: ListChecks, edit: prefixLines('- [ ] ') },
  { label: 'Code', icon: Code, edit: code },
  { label: 'Link', icon: Link2, edit: wrap('[', '](https://)') },
]

let uploadSeq = 0

export function ArtefactEditor({
  artefact,
  onCreateFromLink,
}: {
  artefact: Artefact
  onCreateFromLink: (title: string) => void
}) {
  const qc = useQueryClient()
  const update = useUpdateArtefact(artefact.id)
  const textarea = useRef<HTMLTextAreaElement>(null)
  const pendingSelection = useRef<[number, number] | null>(null)
  const [mode, setMode] = useState<Mode>(() => (isWide() ? 'split' : 'write'))
  const [draft, setDraft] = useState(artefact.body)
  // The body as last saved or loaded. Server data only replaces the draft while there is nothing unsaved.
  const [base, setBase] = useState(artefact.body)
  const [picker, setPicker] = useState<{ afterBrackets: boolean } | null>(null)
  const [uploadError, setUploadError] = useState<string | null>(null)
  if (artefact.body !== base && draft === base) {
    setBase(artefact.body)
    setDraft(artefact.body)
  }
  const dirty = draft !== base
  const blocker = useBlocker(dirty)

  useLayoutEffect(() => {
    const el = textarea.current
    if (el && pendingSelection.current) {
      el.setSelectionRange(...pendingSelection.current)
      pendingSelection.current = null
    }
  })

  function apply(edit: Edit) {
    const el = textarea.current
    const start = el?.selectionStart ?? draft.length
    const end = el?.selectionEnd ?? draft.length
    const next = edit({ value: draft, start, end })
    setDraft(next.value)
    pendingSelection.current = [next.start, next.end]
    el?.focus()
  }

  // Only the body: a title edit elsewhere can never make a body save fail.
  function save() {
    if (!dirty || update.isPending) return
    const body = draft
    update.mutate({ body }, { onSuccess: () => setBase(body) })
  }
  const saveFromShortcut = useEffectEvent(save)

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === 's') {
        e.preventDefault()
        saveFromShortcut()
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [])

  useEffect(() => {
    if (!dirty) return
    const onUnload = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', onUnload)
    return () => window.removeEventListener('beforeunload', onUnload)
  }, [dirty])

  async function uploadInline(files: File[]) {
    setUploadError(null)
    for (const file of files) {
      const placeholder = `<!-- uploading ${file.name.replace(/-->/g, '')} #${++uploadSeq} -->\n`
      apply(insert(placeholder))
      try {
        const stored = await uploadFile(artefact.id, file)
        setDraft((d) => d.replace(placeholder, `${fileMarkdown(stored)}\n`))
        invalidateArtefactViews(qc)
      } catch (err) {
        setDraft((d) => d.replace(placeholder, ''))
        setUploadError(`${file.name}: ${err instanceof Error ? err.message : 'Upload failed'}`)
      }
    }
  }

  const status = update.isPending ? 'Saving…' : dirty ? 'Unsaved changes' : 'Saved'
  const showWrite = mode !== 'preview'
  const showPreview = mode !== 'write'
  const modes = [
    { value: 'write' as const, label: 'Write' },
    { value: 'preview' as const, label: 'Preview' },
    ...(isWide() ? [{ value: 'split' as const, label: 'Split' }] : []),
  ]

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SegmentedControl name="editor-mode" legend="View" hideLegend options={modes} value={mode} onChange={setMode} />
        <div className="flex items-center gap-3">
          <span aria-live="polite" className={cn('text-xs', dirty ? 'text-amber-400' : 'text-fg-muted')}>
            {status}
          </span>
          <Button size="sm" onClick={save} disabled={!dirty} loading={update.isPending}>
            Save
          </Button>
        </div>
      </div>
      {update.isError && (
        <p role="alert" className="text-sm text-red-300">
          {update.error.message}
        </p>
      )}

      <div className={cn('grid gap-4', mode === 'split' && 'lg:grid-cols-2')}>
        {showWrite && (
          <div className="flex flex-col rounded-xl border border-border bg-surface">
            <div role="toolbar" aria-label="Formatting" className="flex flex-wrap gap-0.5 border-b border-border p-1.5">
              {TOOLS.map(({ label, icon: Icon, edit }) => (
                <ToolButton key={label} label={label} onClick={() => apply(edit)}>
                  <Icon className="size-4" />
                </ToolButton>
              ))}
              <ToolButton label="Link artefact" onClick={() => setPicker({ afterBrackets: false })}>
                <Brackets className="size-4" />
              </ToolButton>
              <label
                className="cursor-pointer rounded-md p-1.5 text-fg-muted focus-within:outline-2 focus-within:outline-green-500/70 hover:bg-surface-2 hover:text-fg"
                title="Attach file"
              >
                <input
                  type="file"
                  multiple
                  aria-label="Attach file"
                  className="sr-only"
                  onChange={(e) => {
                    void uploadInline([...(e.target.files ?? [])])
                    e.target.value = ''
                  }}
                />
                <ImageUp aria-hidden className="size-4" />
              </label>
            </div>
            <textarea
              ref={textarea}
              aria-label="Markdown"
              value={draft}
              spellCheck
              placeholder="Write in markdown. [[ links another artefact; paste or drop files to attach them."
              onChange={(e) => {
                const { value, selectionStart } = e.target
                setDraft(value)
                if (value.length > draft.length && value.slice(selectionStart - 2, selectionStart) === '[[') {
                  setPicker({ afterBrackets: true })
                }
              }}
              onPaste={(e) => {
                const files = [...(e.clipboardData?.files ?? [])]
                if (files.length === 0) return
                e.preventDefault()
                void uploadInline(files)
              }}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                const files = [...(e.dataTransfer?.files ?? [])]
                if (files.length === 0) return
                e.preventDefault()
                void uploadInline(files)
              }}
              className="field-sizing-content min-h-96 w-full resize-y bg-transparent p-4 font-mono text-sm leading-relaxed text-fg placeholder:text-fg-faint focus-visible:outline-none"
            />
          </div>
        )}
        {showPreview && (
          <section aria-label="Preview" className="min-h-96 rounded-xl border border-border bg-surface p-5">
            {draft.trim() ? (
              <Markdown body={draft} artefactId={artefact.id} refs={artefact.refs} onCreateFromLink={onCreateFromLink} />
            ) : (
              <p className="text-sm text-fg-faint">Nothing written yet.</p>
            )}
          </section>
        )}
      </div>
      {uploadError && (
        <p role="alert" className="text-sm text-red-300">
          {uploadError}
        </p>
      )}

      <ArtefactFiles artefact={artefact} onInsert={(md) => apply(insert(md))} />

      <LinkPicker
        open={picker !== null}
        onClose={() => setPicker(null)}
        excludeId={artefact.id}
        onPick={(title) => {
          const afterBrackets = picker?.afterBrackets ?? false
          setPicker(null)
          apply(insert(afterBrackets ? `${title}]]` : `[[${title}]]`))
        }}
      />
      <ConfirmDialog
        open={blocker.state === 'blocked'}
        onClose={() => blocker.reset?.()}
        onConfirm={() => blocker.proceed?.()}
        title="Leave without saving?"
        description="Your unsaved changes to this artefact will be lost."
        confirmLabel="Leave"
      />
    </div>
  )
}

function ToolButton({ label, onClick, children }: { label: string; onClick: () => void; children: ReactNode }) {
  return (
    <button
      type="button"
      aria-label={label}
      title={label}
      // Keep the textarea's selection: a mousedown on the button would otherwise blur it first.
      onMouseDown={(e) => e.preventDefault()}
      onClick={onClick}
      className="rounded-md p-1.5 text-fg-muted hover:bg-surface-2 hover:text-fg"
    >
      {children}
    </button>
  )
}
