import { Globe2, Wallet } from 'lucide-react'

import type { ModuleEntry } from './types'

/**
 * Every module the frontend can show. The server decides which are enabled (GET /modules);
 * module code is reached only through these dynamic imports.
 */
export const MODULE_REGISTRY: Record<string, ModuleEntry> = {
  finances: {
    label: 'Finances',
    path: '/finances',
    icon: Wallet,
    load: () => import('./finances/manifest'),
  },
  travelling: {
    label: 'Travelling',
    path: '/travelling',
    icon: Globe2,
    load: () => import('./travelling/manifest'),
  },
}
