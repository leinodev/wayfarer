import { useId, useState, type ChangeEvent } from 'react'

import { errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError } from '@/components/ui/Field'
import { formatDay } from '@/lib/dates'

import {
  isWorking,
  useDownloadExport,
  useExports,
  useImport,
  useRequestExport,
  useStartImport,
  type DataImport,
} from './dataApi'
import { Notice, SettingsSection } from './SettingsSection'

const IMPORT_FAILURES: Record<string, string> = {
  invalid_file: "The file isn't a Wayfarer export, or it is damaged.",
  unsupported_version: 'The file comes from a newer version of Wayfarer than this one.',
  too_large: 'The file is too large to import.',
  account_not_empty: 'Your account already has data. Imports only go into an empty account.',
  upload_missing: "The upload didn't arrive. Try again.",
}

function sizeLabel(bytes: number | null | undefined): string {
  if (!bytes) return ''
  if (bytes < 1024 * 1024) return ` (${Math.max(1, Math.round(bytes / 1024))} KB)`
  return ` (${(bytes / (1024 * 1024)).toFixed(1)} MB)`
}

function DownloadPart() {
  const exports = useExports()
  const request = useRequestExport()
  const download = useDownloadExport()
  const latest = exports.data?.[0]
  const working = isWorking(latest?.status) || (request.isSuccess && !latest)
  // The server answers 410 for an expired export, and pruning marks it expired within the hour.
  const ready = latest?.status === 'ready'

  return (
    <div className="flex flex-col gap-3">
      <p className="text-sm text-fg-muted">
        Everything you have put in Wayfarer, as a ZIP: one JSON file, a CSV per table and your
        files. You can ask for one a day.
      </p>
      <FormError message={request.isError ? errorMessage(request.error) : null} />
      <FormError message={download.isError ? errorMessage(download.error) : null} />
      <div className="flex flex-wrap items-center gap-3">
        <Button
          variant="secondary"
          disabled={working}
          loading={request.isPending}
          onClick={() => request.mutate()}
        >
          Download my data
        </Button>
        {ready && latest && (
          <Button loading={download.isPending} onClick={() => download.mutate(latest.id)}>
            Download ZIP{sizeLabel(latest.size_bytes)}
          </Button>
        )}
      </div>
      {working && <Notice>Preparing your data. We'll email you when it's ready.</Notice>}
      {ready && latest?.expires_at && (
        <p className="text-sm text-fg-muted">Available until {formatDay(latest.expires_at)}.</p>
      )}
    </div>
  )
}

function ImportOutcome({ result }: { result: DataImport }) {
  if (result.status === 'failed') {
    return (
      <FormError
        message={IMPORT_FAILURES[result.error_code ?? ''] ?? "The import didn't work. Nothing was added."}
      />
    )
  }
  if (result.status !== 'ready') return <Notice>Importing… This can take a few minutes.</Notice>
  const total = Object.values(result.counts).reduce((sum, n) => sum + n, 0)
  return (
    <div className="flex flex-col gap-1">
      <Notice>Imported {total} items.</Notice>
      {result.skipped.length > 0 && (
        <p className="text-sm text-fg-muted">
          Skipped data for modules that are off here: {result.skipped.join(', ')}.
        </p>
      )}
    </div>
  )
}

function ImportPart() {
  const start = useStartImport()
  const [importId, setImportId] = useState<string | null>(null)
  const status = useImport(importId)
  const inputId = useId()
  const hintId = useId()

  const onFile = (e: ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    e.target.value = ''
    if (!file) return
    setImportId(null)
    start.mutate(file, { onSuccess: (record) => setImportId(record.id) })
  }

  return (
    <div className="flex flex-col gap-3 border-t border-border pt-4">
      <div className="flex flex-col gap-1.5 text-sm">
        <label htmlFor={inputId} className="font-medium">
          Import an export
        </label>
        <p id={hintId} className="text-fg-muted">
          Moving from another Wayfarer server? Import its ZIP here. Imports only go into an empty
          account.
        </p>
        <input
          id={inputId}
          aria-describedby={hintId}
          type="file"
          accept=".zip,application/zip"
          disabled={start.isPending || isWorking(status.data?.status)}
          onChange={onFile}
          className="text-sm file:mr-3 file:rounded-md file:border file:border-border file:bg-surface file:px-3 file:py-1.5 file:text-fg"
        />
      </div>
      <FormError message={start.isError ? errorMessage(start.error) : null} />
      {start.isPending && <Notice>Uploading…</Notice>}
      {status.data && <ImportOutcome result={status.data} />}
    </div>
  )
}

export function DataSection() {
  return (
    <SettingsSection title="Your data" description="Take a copy of your data, or bring it from elsewhere.">
      <DownloadPart />
      <ImportPart />
    </SettingsSection>
  )
}
