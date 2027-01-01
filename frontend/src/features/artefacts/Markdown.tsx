import { useMemo, type ReactNode } from 'react'
import ReactMarkdown, { defaultUrlTransform } from 'react-markdown'
import { Link } from 'react-router'
import remarkGfm from 'remark-gfm'

import { fileUrl, type Artefact } from './api'
import { remarkWikilinks, titleKey, WIKILINK_SCHEME } from './wikilinks'

type Refs = Artefact['refs']
const FILE_SCHEME = 'file:'

// defaultUrlTransform blanks unknown schemes (javascript:, data:, …) — and also ours, so let ours through.
const allowUrl = (url: string) =>
  url.startsWith(WIKILINK_SCHEME) || url.startsWith(FILE_SCHEME) ? url : defaultUrlTransform(url)

const remarkPlugins = [remarkGfm, remarkWikilinks]

function WikiLink({
  title,
  entry,
  onCreate,
  children,
}: {
  title: string
  entry: Refs[number] | undefined
  onCreate: (title: string) => void
  children: ReactNode
}) {
  if (entry?.artefact) {
    return (
      <Link to={`/artefacts/${entry.artefact.id}`} className="wikilink">
        {children}
      </Link>
    )
  }
  // Unresolved, or typed since the last save (refs only change on save).
  return (
    <button
      type="button"
      className="wikilink wikilink-unresolved"
      aria-label={`Create artefact ${title}`}
      title={`No artefact called “${title}” yet. Create it`}
      onClick={() => onCreate(title)}
    >
      {children}
    </button>
  )
}

/** Renders artefact markdown. Raw HTML is never rendered (no rehype-raw): it shows as text. */
export function Markdown({
  body,
  artefactId,
  refs,
  onCreateFromLink,
}: {
  body: string
  artefactId: string
  refs: Refs
  onCreateFromLink: (title: string) => void
}) {
  const byKey = useMemo(() => new Map(refs.map((r) => [r.key, r])), [refs])
  return (
    <div className="prose-wayfarer">
      <ReactMarkdown
        remarkPlugins={remarkPlugins}
        urlTransform={allowUrl}
        components={{
          a: ({ href = '', children }) => {
            if (href.startsWith(WIKILINK_SCHEME)) {
              const title = decodeURIComponent(href.slice(WIKILINK_SCHEME.length))
              return (
                <WikiLink title={title} entry={byKey.get(titleKey(title))} onCreate={onCreateFromLink}>
                  {children}
                </WikiLink>
              )
            }
            if (href.startsWith(FILE_SCHEME)) {
              return (
                <a href={fileUrl(artefactId, href.slice(FILE_SCHEME.length))} target="_blank" rel="noopener">
                  {children}
                </a>
              )
            }
            return (
              <a href={href} target="_blank" rel="noopener noreferrer nofollow">
                {children}
              </a>
            )
          },
          img: ({ src, alt }) => (
            <img
              src={
                typeof src === 'string' && src.startsWith(FILE_SCHEME)
                  ? fileUrl(artefactId, src.slice(FILE_SCHEME.length))
                  : src
              }
              alt={alt ?? ''}
              loading="lazy"
              className="max-w-full rounded-lg"
            />
          ),
        }}
      >
        {body}
      </ReactMarkdown>
    </div>
  )
}
