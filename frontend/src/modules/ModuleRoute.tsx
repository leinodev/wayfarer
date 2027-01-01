import { Suspense, use } from 'react'
import { Navigate } from 'react-router'

import { ModuleBoundary } from './ModuleBoundary'
import { loadManifest, useModulesState } from './useModules'

function Page({ id }: { id: string }) {
  const { Page: ModulePage } = use(loadManifest(id))
  return <ModulePage />
}

/** A module's page, or home when the module is off (or the module list failed). */
export function ModuleRoute({ id }: { id: string }) {
  const { modules, settled } = useModulesState()
  if (!settled) return null
  if (!modules.some((m) => m.id === id)) return <Navigate to="/" replace />
  return (
    <ModuleBoundary moduleId={id} fallback={<p className="text-sm text-fg-muted">This section couldn't load.</p>}>
      <Suspense fallback={null}>
        <Page id={id} />
      </Suspense>
    </ModuleBoundary>
  )
}
