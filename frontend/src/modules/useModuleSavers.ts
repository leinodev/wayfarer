import { useCallback, useRef } from 'react'

import type { EntitySaver } from './types'

/**
 * Collects the savers that module form sections register, so the host form can run them once
 * its own entity is saved. `afterSave` runs them all (failures are each module's to report),
 * then calls `done`; with none registered it calls `done` at once, so core behaves as before.
 */
export function useModuleSavers() {
  const savers = useRef(new Set<EntitySaver>())
  const registerSave = useCallback((save: EntitySaver) => {
    savers.current.add(save)
    return () => {
      savers.current.delete(save)
    }
  }, [])
  const afterSave = useCallback((entityId: string, done: () => void) => {
    const pending = [...savers.current]
    if (pending.length === 0) return done()
    void Promise.allSettled(pending.map((save) => Promise.resolve().then(() => save(entityId)))).then(done)
  }, [])
  return { registerSave, afterSave }
}
