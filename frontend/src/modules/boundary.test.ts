import { describe, expect, it } from 'vitest'

// Core code may reach a module only through the registry's dynamic import(), so a module can be
// deleted or broken without touching anything else (see registry.ts).
const sources = import.meta.glob<string>('/src/**/*.{ts,tsx}', {
  query: '?raw',
  import: 'default',
  eager: true,
})

// Every folder under src/modules/ with a manifest is a module.
const MODULE_IDS = Object.keys(import.meta.glob('/src/modules/*/manifest.tsx')).map(
  (path) => path.split('/')[3],
)

const absolute = (id: string) => ['modules', id].join('/') + '/'
const relative = (id: string) => ['.', id, ''].join('/')
const mentions = (text: string, id: string) => text.includes(absolute(id)) || text.includes(relative(id))

describe('module import boundary', () => {
  it('finds every module', () => {
    expect(MODULE_IDS).toEqual(expect.arrayContaining(['finances', 'travelling']))
  })

  it.each(MODULE_IDS)('keeps core and other modules free of %s imports', (id) => {
    const offenders = Object.entries(sources)
      .filter(([path]) => !path.startsWith(`/src/modules/${id}/`))
      .filter(([path]) => path !== '/src/modules/registry.ts')
      .filter(([, text]) => mentions(text, id))
      .map(([path]) => path)
    expect(offenders).toEqual([])
  })

  it.each(MODULE_IDS)('lets the registry load %s only lazily', (id) => {
    const registry = sources['/src/modules/registry.ts']
    expect(registry).toBeDefined()
    const lines = registry.split('\n').filter((line) => mentions(line, id))
    expect(lines.length).toBeGreaterThan(0)
    for (const line of lines) expect(line).toMatch(new RegExp(`import\\(\\s*['"]\\./${id}/`))
  })
})
