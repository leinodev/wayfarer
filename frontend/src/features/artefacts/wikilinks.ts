/**
 * [[wikilink]] grammar, mirroring backend/app/services/wikilinks.py. Both are tested against the
 * same vectors, so the server's refs and the rendered links agree.
 */
import type { Link, Parent, PhrasingContent, Root, Text } from 'mdast'

export const MAX_REFS = 200

// [[Title]], [[Title#heading]], [[Title|alias]]; no brackets, pipes or newlines in the title.
const WIKILINK_SOURCE = String.raw`\[\[([^[\]|#\n]{1,120})(?:#[^[\]|\n]*)?(?:\|([^[\]\n]{0,120}))?\]\]`
// A fenced block runs to its closing fence, or to the end of the text when never closed.
const FENCE = /^(`{3,}|~{3,})[^\n]*\n[\s\S]*?(?:^\1[ \t]*$|(?![\s\S]))/gm
const INLINE_CODE = /`[^`\n]+`/g

/** A fresh regex per call: a shared global regex keeps `lastIndex` between calls. */
export const wikilinkPattern = () => new RegExp(WIKILINK_SOURCE, 'g')

export type WikiLink = { title: string; key: string }

export const normalizeTitle = (title: string) => title.trim().split(/\s+/).filter(Boolean).join(' ')
export const titleKey = (title: string) => normalizeTitle(title).toLowerCase()

/** Distinct targets in first-seen order, ignoring code; at most MAX_REFS. */
export function extractWikilinks(body: string): WikiLink[] {
  const text = body.replace(FENCE, '').replace(INLINE_CODE, '')
  const seen = new Map<string, WikiLink>()
  for (const match of text.matchAll(wikilinkPattern())) {
    const title = normalizeTitle(match[1])
    const key = title.toLowerCase()
    if (title && !seen.has(key)) seen.set(key, { title, key })
    if (seen.size >= MAX_REFS) break
  }
  return [...seen.values()]
}

/** Prefix of the mdast link url for a wikilink; the rest is the encoded, normalised title. */
export const WIKILINK_SCHEME = 'wikilink:'

function splitText(node: Text): PhrasingContent[] | null {
  const out: PhrasingContent[] = []
  let last = 0
  for (const match of node.value.matchAll(wikilinkPattern())) {
    const title = normalizeTitle(match[1])
    if (!title) continue
    const start = match.index
    if (start > last) out.push({ type: 'text', value: node.value.slice(last, start) })
    const label = match[2]?.trim() || title
    const link: Link = {
      type: 'link',
      url: WIKILINK_SCHEME + encodeURIComponent(title),
      children: [{ type: 'text', value: label }],
    }
    out.push(link)
    last = start + match[0].length
  }
  if (out.length === 0) return null
  if (last < node.value.length) out.push({ type: 'text', value: node.value.slice(last) })
  return out
}

function walk(parent: Parent) {
  const next: Parent['children'] = []
  let changed = false
  for (const child of parent.children) {
    if (child.type === 'text') {
      const parts = splitText(child)
      if (parts) {
        next.push(...parts)
        changed = true
        continue
      }
    } else if ('children' in child && child.type !== 'link' && child.type !== 'linkReference') {
      // Code and inline code are their own node types with a `value`, so they are never walked.
      walk(child)
    }
    next.push(child)
  }
  if (changed) parent.children = next as typeof parent.children
}

/** remark plugin: turns [[Title|alias]] in text into links with a `wikilink:` url. */
export function remarkWikilinks() {
  return (tree: Root) => walk(tree)
}
