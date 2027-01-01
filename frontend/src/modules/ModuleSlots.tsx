import { Suspense, use } from 'react'

import { ModuleBoundary } from './ModuleBoundary'
import type { SlotName, SlotProps } from './types'
import { loadManifest, useModules } from './useModules'

function Slot<S extends SlotName>({ id, slot, props }: { id: string; slot: S; props: SlotProps[S] }) {
  const Component = use(loadManifest(id))[slot] as React.ComponentType<SlotProps[S]> | undefined
  return Component ? <Component {...props} /> : null
}

/** Renders `slot` for every enabled module, each isolated from core and from the others. */
export function ModuleSlots<S extends SlotName>({ slot, ...props }: { slot: S } & SlotProps[S]) {
  const modules = useModules()
  return modules.map(({ id }) => (
    <ModuleBoundary key={id} moduleId={id}>
      <Suspense fallback={null}>
        <Slot id={id} slot={slot} props={props as unknown as SlotProps[S]} />
      </Suspense>
    </ModuleBoundary>
  ))
}
