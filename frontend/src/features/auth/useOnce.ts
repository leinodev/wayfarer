import { useEffect, useRef } from 'react'

/** Run `effect` once per distinct non-null `key` (links must be used once, even in StrictMode). */
export function useOncePerKey(key: string | null, effect: (key: string) => void) {
  const done = useRef<string | null>(null)
  useEffect(() => {
    if (key === null || done.current === key) return
    done.current = key
    effect(key)
  }, [key, effect])
}
