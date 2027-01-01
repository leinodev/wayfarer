import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'

import { Landing, renderRoutes } from '@/test/utils'

import type { Artefact } from './api'
import { Markdown } from './Markdown'

type Refs = Artefact['refs']

const refs: Refs = [
  { title: 'Course syllabus', key: 'course syllabus', artefact: { id: 'syl', title: 'Course Syllabus', goal_id: null } },
  { title: 'Interview prep', key: 'interview prep', artefact: null },
]

function setup(body: string, onCreateFromLink = vi.fn()) {
  const view = renderRoutes(
    [
      { path: '/', element: <Markdown body={body} artefactId="a1" refs={refs} onCreateFromLink={onCreateFromLink} /> },
      { path: '/artefacts/:id', element: <Landing name="artefact" /> },
    ],
    '/',
  )
  return { ...view, onCreateFromLink }
}

describe('Markdown', () => {
  it('follows a resolved wikilink, showing its alias', async () => {
    const { user } = setup('Read [[course  syllabus|the syllabus]] first.')
    const link = screen.getByRole('link', { name: 'the syllabus' })
    expect(link).toHaveAttribute('href', '/artefacts/syl')
    await user.click(link)
    expect(await screen.findByText('landed on artefact')).toBeInTheDocument()
  })

  it('offers to create the target of an unresolved wikilink', async () => {
    const { user, onCreateFromLink } = setup('Next: [[Interview prep]]')
    await user.click(screen.getByRole('button', { name: 'Create artefact Interview prep' }))
    expect(onCreateFromLink).toHaveBeenCalledWith('Interview prep')
  })

  it('treats a link typed since the last save as unresolved', () => {
    setup('[[Brand new]]')
    expect(screen.getByRole('button', { name: 'Create artefact Brand new' })).toBeInTheDocument()
  })

  it('leaves wikilinks inside code alone', () => {
    setup('`[[Course syllabus]]`')
    expect(screen.queryByRole('link')).not.toBeInTheDocument()
    expect(screen.getByText('[[Course syllabus]]')).toBeInTheDocument()
  })

  it('serves attachments from the API', () => {
    const { container } = setup('![chart](file:abc) and [cv](file:def)')
    expect(container.querySelector('img')).toHaveAttribute('src', '/api/artefacts/a1/files/abc/content')
    expect(screen.getByRole('link', { name: 'cv' })).toHaveAttribute('href', '/api/artefacts/a1/files/def/content')
  })

  it('renders raw HTML as text and strips dangerous urls', () => {
    const { container } = setup('<script>alert(1)</script>\n\n[x](javascript:alert(1))')
    expect(container.querySelector('script')).toBeNull()
    expect(screen.getByText('<script>alert(1)</script>')).toBeInTheDocument()
    expect(screen.getByText('x').closest('a')?.getAttribute('href') ?? '').toBe('')
  })

  it('opens external links safely and supports GFM tables', () => {
    setup('[site](https://example.com)\n\n| a | b |\n|---|---|\n| 1 | 2 |')
    const link = screen.getByRole('link', { name: 'site' })
    expect(link).toHaveAttribute('target', '_blank')
    expect(link.getAttribute('rel')).toContain('noopener')
    expect(screen.getByRole('table')).toBeInTheDocument()
  })
})
