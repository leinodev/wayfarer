/**
 * jsdom has no `matchMedia`. The test setup installs this stub: every query answers "desktop"
 * (false) unless a test switches to a phone width with `mobileViewport()`.
 */
type Listener = (e: MediaQueryListEvent) => void

let mobile = false
const lists = new Set<{ query: string; listeners: Set<Listener> }>()

/** `(max-width: Npx)` queries match on a phone; everything else doesn't. */
function matches(query: string): boolean {
  return mobile && /max-width/.test(query)
}

function notify() {
  for (const list of lists) {
    for (const l of list.listeners) l({ matches: matches(list.query), media: list.query } as MediaQueryListEvent)
  }
}

export function installMatchMedia() {
  window.matchMedia = (query: string) => {
    const list = { query, listeners: new Set<Listener>() }
    lists.add(list)
    return {
      get matches() {
        return matches(query)
      },
      media: query,
      onchange: null,
      addEventListener: (_: string, l: Listener) => list.listeners.add(l),
      removeEventListener: (_: string, l: Listener) => list.listeners.delete(l),
      addListener: (l: Listener) => list.listeners.add(l),
      removeListener: (l: Listener) => list.listeners.delete(l),
      dispatchEvent: () => true,
    } as unknown as MediaQueryList
  }
}

/** Pretend the screen is a phone (375 px wide) until `resetViewport()`. */
export function mobileViewport() {
  mobile = true
  notify()
}

export function resetViewport() {
  mobile = false
  notify()
}
