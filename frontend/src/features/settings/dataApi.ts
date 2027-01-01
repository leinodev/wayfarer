import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'
import { postForm, presignedForm } from '@/lib/postForm'

export type DataExport = Schemas['ExportOut']
export type DataImport = Schemas['ImportOut']
type ImportCreated = Schemas['ImportCreatedOut']

const exportsKey = ['data-exports'] as const
const WORKING = new Set(['pending', 'running'])

export const isWorking = (status: string | undefined) => status !== undefined && WORKING.has(status)

export function useExports() {
  return useQuery({
    queryKey: exportsKey,
    queryFn: () => api<DataExport[]>('/users/me/exports'),
    refetchInterval: (query) => (isWorking(query.state.data?.[0]?.status) ? 5000 : false),
  })
}

export function useRequestExport() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: () => api<DataExport>('/users/me/exports', { method: 'POST' }),
    onSuccess: () => qc.invalidateQueries({ queryKey: exportsKey }),
  })
}

/** Links expire after a few minutes, so each download asks for a fresh one. */
export function useDownloadExport() {
  return useMutation({
    mutationFn: (id: string) => api<Schemas['DownloadOut']>(`/users/me/exports/${id}/download`),
    onSuccess: ({ url }) => window.location.assign(url),
  })
}

/** Ask for an upload slot, send the ZIP straight to storage, then start the import job. */
export function useStartImport() {
  return useMutation({
    mutationFn: async (file: File) => {
      const { id, upload } = await api<ImportCreated>('/users/me/imports', { method: 'POST' })
      await postForm(upload.url, presignedForm(upload.fields, file))
      return api<DataImport>(`/users/me/imports/${id}/start`, { method: 'POST' })
    },
  })
}

export function useImport(id: string | null) {
  return useQuery({
    queryKey: ['data-import', id],
    queryFn: () => api<DataImport>(`/users/me/imports/${id}`),
    enabled: id !== null,
    refetchInterval: (query) => (isWorking(query.state.data?.status ?? 'pending') ? 2000 : false),
  })
}
