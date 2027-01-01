import '@testing-library/jest-dom/vitest'

import { cleanup } from '@testing-library/react'
import { cloneElement, isValidElement, type ReactNode } from 'react'
import { afterAll, afterEach, beforeAll, vi } from 'vitest'

import { server } from './server'
import { installMatchMedia, resetViewport } from './viewport'

installMatchMedia()

// jsdom has no layout, so Recharts' ResponsiveContainer would measure 0x0 and render nothing.
vi.mock('recharts', async (importOriginal) => {
  const actual = await importOriginal<typeof import('recharts')>()
  return {
    ...actual,
    ResponsiveContainer: ({ children }: { children: ReactNode }) =>
      isValidElement(children)
        ? cloneElement(children as React.ReactElement<{ width: number; height: number }>, {
            width: 600,
            height: 240,
          })
        : children,
  }
})

beforeAll(() => server.listen({ onUnhandledFrame: 'error' }))
afterEach(() => {
  server.resetHandlers()
  cleanup()
  resetViewport()
  localStorage.clear()
})
afterAll(() => server.close())
