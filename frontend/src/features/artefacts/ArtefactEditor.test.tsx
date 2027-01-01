import { fireEvent, screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { Link } from 'react-router'
import { describe, expect, it, vi } from 'vitest'

import { makeArtefact, makeArtefactFile, makeArtefactSummary, type Artefact } from '@/test/fixtures'
import { api, mockSignedIn, server } from '@/test/server'
import { Landing, renderRoutes } from '@/test/utils'

import { ArtefactEditor } from './ArtefactEditor'

const S3 = 'http://s3.test/wayfarer'
const CORS = { 'Access-Control-Allow-Origin': '*' }

function setup(artefact: Artefact = makeArtefact({ id: 'a1', body: 'hello world' })) {
  mockSignedIn()
  const patches: unknown[] = []
  server.use(
    http.patch(api('/artefacts/a1'), async ({ request }) => {
      const body = (await request.json()) as { body: string }
      patches.push(body)
      return HttpResponse.json({ ...artefact, body: body.body })
    }),
  )
  const view = renderRoutes(
    [
      {
        path: '/artefacts/a1',
        element: (
          <>
            <Link to="/elsewhere">Away</Link>
            <ArtefactEditor artefact={artefact} onCreateFromLink={vi.fn()} />
          </>
        ),
      },
      { path: '/elsewhere', element: <Landing name="elsewhere" /> },
    ],
    '/artefacts/a1',
  )
  const textarea = screen.getByRole('textbox', { name: 'Markdown' }) as HTMLTextAreaElement
  return { ...view, patches, textarea }
}

describe('ArtefactEditor', () => {
  it('wraps the selection in bold', async () => {
    const { user, textarea } = setup()
    textarea.setSelectionRange(6, 11)
    await user.click(screen.getByRole('button', { name: 'Bold' }))
    expect(textarea.value).toBe('hello **world**')
  })

  it('prefixes the current line for headings', async () => {
    const { user, textarea } = setup()
    textarea.setSelectionRange(3, 3)
    await user.click(screen.getByRole('button', { name: 'Heading' }))
    expect(textarea.value).toBe('## hello world')
  })

  it('saves the body with ⌘S', async () => {
    const { user, textarea, patches } = setup()
    await user.type(textarea, '!')
    expect(screen.getByText('Unsaved changes')).toBeInTheDocument()
    await user.keyboard('{Meta>}s{/Meta}')
    expect(await screen.findByText('Saved')).toBeInTheDocument()
    expect(patches).toEqual([{ body: 'hello world!' }])
  })

  it('opens the link picker on [[ and inserts the chosen title', async () => {
    server.use(
      http.get(api('/artefacts'), () =>
        HttpResponse.json([makeArtefactSummary({ id: 'syl', title: 'Course syllabus' }), makeArtefactSummary({ id: 'a1', title: 'Self' })]),
      ),
    )
    const { user, textarea } = setup(makeArtefact({ id: 'a1', body: '' }))
    // user-event treats `[` as a key descriptor: `[[` types one bracket.
    await user.type(textarea, 'see [[[[')
    const dialog = await screen.findByRole('dialog', { name: 'Link an artefact' })
    expect(within(dialog).queryByRole('button', { name: /Self/ })).not.toBeInTheDocument()
    await user.click(await within(dialog).findByRole('button', { name: /Course syllabus/ }))
    expect(textarea.value).toBe('see [[Course syllabus]]')
  })

  it('previews the unsaved markdown', async () => {
    const { user, textarea } = setup(makeArtefact({ id: 'a1', body: '' }))
    await user.type(textarea, '# Plan')
    await user.click(screen.getByRole('radio', { name: 'Preview' }))
    expect(screen.getByRole('heading', { name: 'Plan' })).toBeInTheDocument()
  })

  it('asks before leaving with unsaved changes', async () => {
    const { user, textarea } = setup()
    await user.type(textarea, '!')
    await user.click(screen.getByRole('link', { name: 'Away' }))
    const dialog = await screen.findByRole('dialog', { name: 'Leave without saving?' })
    await user.click(within(dialog).getByRole('button', { name: 'Leave' }))
    expect(await screen.findByText('landed on elsewhere')).toBeInTheDocument()
  })

  it('uploads a pasted image and inserts it', async () => {
    const pending = makeArtefactFile({ id: 'f1', filename: 'pic.png', content_type: 'image/png', status: 'pending' })
    server.use(
      http.post(api('/artefacts/a1/files'), () =>
        HttpResponse.json({ file: pending, upload: { url: S3, fields: { key: 'k' } } }, { status: 201 }),
      ),
      http.post(S3, () => new HttpResponse(null, { status: 204, headers: CORS })),
      http.post(api('/artefacts/a1/files/f1/complete'), () => HttpResponse.json({ ...pending, status: 'ready' })),
    )
    const { textarea } = setup(makeArtefact({ id: 'a1', body: '' }))
    const file = new File(['png'], 'pic.png', { type: 'image/png' })
    fireEvent.paste(textarea, { clipboardData: { files: [file], types: ['Files'], getData: () => '' } })
    await vi.waitFor(() => expect(textarea.value).toBe('![pic.png](file:f1)\n'))
  })
})
