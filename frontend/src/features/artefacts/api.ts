import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'
import { postForm, presignedForm } from '@/lib/postForm'

export type Artefact = Schemas['ArtefactOut']
export type ArtefactSummary = Schemas['ArtefactSummaryOut']
export type ArtefactFile = Schemas['ArtefactFileOut']
export type ArtefactIn = Schemas['ArtefactIn']
export type ArtefactUpdate = Schemas['ArtefactUpdate']
type FileUpload = Schemas['FileUploadOut']

export type ArtefactFilters = { goalId?: string; q?: string; unattached?: boolean }

export const artefactKeys = {
  all: ['artefacts'] as const,
  list: (filters: ArtefactFilters) => ['artefacts', filters] as const,
  detail: (id: string) => ['artefact', id] as const,
}

/** Artefact changes move backlinks on other artefacts, the graph layer, the calendar and goal counts. */
export function invalidateArtefactViews(qc: QueryClient, { goalId }: { goalId?: string | null } = {}) {
  void qc.invalidateQueries({ queryKey: artefactKeys.all })
  void qc.invalidateQueries({ queryKey: ['artefact'] })
  void qc.invalidateQueries({ queryKey: ['graph'] })
  void qc.invalidateQueries({ queryKey: ['calendar'] })
  if (goalId) void qc.invalidateQueries({ queryKey: ['goal', goalId] })
}

export function useArtefacts(filters: ArtefactFilters, enabled = true) {
  const params = new URLSearchParams()
  if (filters.goalId) params.set('goal_id', filters.goalId)
  if (filters.q) params.set('q', filters.q)
  if (filters.unattached) params.set('unattached', 'true')
  const qs = params.toString()
  return useQuery({
    queryKey: artefactKeys.list(filters),
    queryFn: () => api<ArtefactSummary[]>(`/artefacts${qs ? `?${qs}` : ''}`),
    enabled,
  })
}

export function useArtefact(id: string) {
  return useQuery({ queryKey: artefactKeys.detail(id), queryFn: () => api<Artefact>(`/artefacts/${id}`) })
}

export function useCreateArtefact() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: ArtefactIn) => api<Artefact>('/artefacts', { method: 'POST', json: body }),
    onSuccess: (artefact) => {
      qc.setQueryData(artefactKeys.detail(artefact.id), artefact)
      invalidateArtefactViews(qc, { goalId: artefact.goal?.id })
    },
  })
}

export function useUpdateArtefact(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (body: ArtefactUpdate) => api<Artefact>(`/artefacts/${id}`, { method: 'PATCH', json: body }),
    onSuccess: (artefact) => {
      const before = qc.getQueryData<Artefact>(artefactKeys.detail(id))
      qc.setQueryData(artefactKeys.detail(id), artefact)
      invalidateArtefactViews(qc, { goalId: artefact.goal?.id })
      // Moving to another goal changes the old goal's count too.
      if (before?.goal && before.goal.id !== artefact.goal?.id) {
        void qc.invalidateQueries({ queryKey: ['goal', before.goal.id] })
      }
    },
  })
}

export function useDeleteArtefact(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<void>(`/artefacts/${id}`, { method: 'DELETE' }),
    onSuccess: () => {
      const before = qc.getQueryData<Artefact>(artefactKeys.detail(id))
      qc.removeQueries({ queryKey: artefactKeys.detail(id) })
      invalidateArtefactViews(qc, { goalId: before?.goal?.id })
    },
  })
}

export function useDeleteFile(artefactId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (fileId: string) => api<void>(`/artefacts/${artefactId}/files/${fileId}`, { method: 'DELETE' }),
    onSuccess: () => invalidateArtefactViews(qc),
  })
}

const MIME_BY_EXTENSION: Record<string, string> = {
  md: 'text/markdown',
  markdown: 'text/markdown',
  csv: 'text/csv',
  txt: 'text/plain',
  json: 'application/json',
}

/** Browsers leave `type` empty for many text files; storage needs a concrete type to match the policy. */
export function mimeOf(file: File): string {
  if (file.type) return file.type
  const dot = file.name.lastIndexOf('.')
  const ext = dot > 0 ? file.name.slice(dot + 1).toLowerCase() : ''
  return MIME_BY_EXTENSION[ext] ?? 'application/octet-stream'
}

/** Request a presigned slot, send the bytes straight to storage, then confirm with the API. */
export async function uploadFile(
  artefactId: string,
  file: File,
  onProgress?: (fraction: number) => void,
): Promise<ArtefactFile> {
  const { file: pending, upload } = await api<FileUpload>(`/artefacts/${artefactId}/files`, {
    method: 'POST',
    json: { filename: file.name, content_type: mimeOf(file), size_bytes: file.size },
  })
  await postForm(upload.url, presignedForm(upload.fields, file), onProgress)
  return api<ArtefactFile>(`/artefacts/${artefactId}/files/${pending.id}/complete`, { method: 'POST' })
}

export const fileUrl = (artefactId: string, fileId: string) => `/api/artefacts/${artefactId}/files/${fileId}/content`
