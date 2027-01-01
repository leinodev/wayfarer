import { useQuery } from '@tanstack/react-query'
import { useMemo } from 'react'

import { api, type Schemas } from '@/api/client'

import { MODULE_REGISTRY } from './registry'
import type { ModuleEntry, ModuleManifest } from './types'

export type EnabledModule = ModuleEntry & { id: string }

/** Enabled modules the frontend knows. Pending or failed counts as none, so core never waits. */
export function useModulesState(): { modules: EnabledModule[]; settled: boolean } {
  const query = useQuery({
    queryKey: ['modules'],
    queryFn: () => api<Schemas['ModuleOut'][]>('/modules'),
    staleTime: Infinity,
    retry: false,
  })
  const modules = useMemo(
    () =>
      (query.data ?? [])
        .filter((m) => Object.hasOwn(MODULE_REGISTRY, m.id))
        .map((m) => ({ id: m.id, ...MODULE_REGISTRY[m.id] })),
    [query.data],
  )
  return { modules, settled: !query.isPending }
}

export function useModules(): EnabledModule[] {
  return useModulesState().modules
}

/** Whether module `id` is enabled (false while the list loads), for features spanning modules. */
export function useModuleEnabled(id: string): boolean {
  return useModules().some((m) => m.id === id)
}

const manifests = new Map<string, Promise<ModuleManifest>>()

/** One shared promise per module, so `use()` sees the same one on every render. */
export function loadManifest(id: string): Promise<ModuleManifest> {
  let promise = manifests.get(id)
  if (!promise) {
    promise = MODULE_REGISTRY[id].load().then((m) => m.default)
    manifests.set(id, promise)
  }
  return promise
}
