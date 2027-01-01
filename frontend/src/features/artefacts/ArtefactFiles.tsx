import { useQueryClient } from '@tanstack/react-query'
import { Download, File as FileIcon, FileImage, FileText, Paperclip, Plus, Trash2 } from 'lucide-react'
import { useState } from 'react'

import { Card } from '@/components/ui/Card'
import { ConfirmDialog } from '@/components/ui/Dialog'
import { ProgressBar } from '@/components/ui/ProgressBar'
import { formatBytes } from '@/lib/format'

import { fileUrl, invalidateArtefactViews, uploadFile, useDeleteFile, type Artefact, type ArtefactFile } from './api'
import { fileMarkdown, isImage } from './fileMarkdown'

function TypeIcon({ type }: { type: string }) {
  const Icon = isImage(type) ? FileImage : type.startsWith('text/') || type === 'application/pdf' ? FileText : FileIcon
  return <Icon aria-hidden className="size-4 shrink-0 text-fg-muted" />
}

type InFlight = { id: string; name: string; progress: number; error?: string }

export function ArtefactFiles({ artefact, onInsert }: { artefact: Artefact; onInsert: (markdown: string) => void }) {
  const qc = useQueryClient()
  const remove = useDeleteFile(artefact.id)
  const [confirming, setConfirming] = useState<ArtefactFile | null>(null)
  const [uploads, setUploads] = useState<InFlight[]>([])
  const files = artefact.files.filter((f) => f.status === 'ready')

  const patch = (id: string, change: Partial<InFlight>) =>
    setUploads((list) => list.map((u) => (u.id === id ? { ...u, ...change } : u)))

  async function upload(list: File[]) {
    for (const file of list) {
      const id = crypto.randomUUID()
      setUploads((all) => [...all, { id, name: file.name, progress: 0 }])
      try {
        await uploadFile(artefact.id, file, (progress) => patch(id, { progress }))
        setUploads((all) => all.filter((u) => u.id !== id))
        invalidateArtefactViews(qc)
      } catch (err) {
        patch(id, { error: err instanceof Error ? err.message : 'Upload failed' })
      }
    }
  }

  return (
    <Card className="p-4">
      <h2 className="flex items-center gap-2 text-sm font-semibold">
        <Paperclip aria-hidden className="size-4 text-fg-muted" />
        Files
        <span className="font-normal text-fg-muted">{files.length}</span>
      </h2>
      {files.length > 0 && (
        <ul className="mt-3 flex flex-col divide-y divide-border">
          {files.map((f) => (
            <li key={f.id} aria-label={f.filename} className="flex items-center gap-2 py-2 text-sm">
              <TypeIcon type={f.content_type} />
              <span className="min-w-0 flex-1 truncate">{f.filename}</span>
              <span className="tabular shrink-0 text-xs text-fg-muted">{formatBytes(f.size_bytes)}</span>
              <button
                type="button"
                aria-label={`Insert ${f.filename}`}
                title="Insert into the text"
                onClick={() => onInsert(fileMarkdown(f))}
                className="rounded-md p-1 text-fg-muted hover:bg-surface-2 hover:text-fg"
              >
                <Plus aria-hidden className="size-4" />
              </button>
              <a
                href={fileUrl(artefact.id, f.id)}
                download={f.filename}
                aria-label={`Download ${f.filename}`}
                className="rounded-md p-1 text-fg-muted hover:bg-surface-2 hover:text-fg"
              >
                <Download aria-hidden className="size-4" />
              </a>
              <button
                type="button"
                aria-label={`Delete ${f.filename}`}
                onClick={() => setConfirming(f)}
                className="rounded-md p-1 text-fg-muted hover:bg-red-900 hover:text-red-300"
              >
                <Trash2 aria-hidden className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      )}
      {uploads.length > 0 && (
        <ul className="mt-3 flex flex-col gap-2" aria-label="Uploads">
          {uploads.map((u) => (
            <li key={u.id} className="text-sm">
              <div className="flex justify-between gap-2">
                <span className="truncate">{u.name}</span>
                {u.error && (
                  <button
                    type="button"
                    className="text-xs text-fg-muted hover:text-fg"
                    onClick={() => setUploads((all) => all.filter((x) => x.id !== u.id))}
                  >
                    Dismiss
                  </button>
                )}
              </div>
              {u.error ? (
                <p role="alert" className="text-xs text-red-300">
                  {u.error}
                </p>
              ) : (
                <ProgressBar value={u.progress} label={`Uploading ${u.name}`} size="sm" className="mt-1" />
              )}
            </li>
          ))}
        </ul>
      )}
      <label className="mt-3 flex cursor-pointer flex-col items-center gap-1 rounded-lg border border-dashed border-border px-3 py-4 text-center text-sm text-fg-muted focus-within:outline-2 focus-within:outline-green-500/70 hover:border-border-strong hover:text-fg">
        <input
          type="file"
          multiple
          className="sr-only"
          onChange={(e) => {
            void upload([...(e.target.files ?? [])])
            e.target.value = ''
          }}
        />
        Add files
        <span className="text-xs text-fg-faint">Images, PDFs, text and office files up to 25 MB</span>
      </label>
      <ConfirmDialog
        open={confirming !== null}
        onClose={() => setConfirming(null)}
        title={`Delete ${confirming?.filename ?? 'file'}?`}
        description="Links to it in the text will stop working."
        pending={remove.isPending}
        onConfirm={() => {
          if (!confirming) return
          remove.mutate(confirming.id, { onSettled: () => setConfirming(null) })
        }}
      />
    </Card>
  )
}
