import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { makeArtefact, makeArtefactFile } from '@/test/fixtures'
import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { ArtefactFiles } from './ArtefactFiles'

const files = [
  makeArtefactFile({ id: 'f1', filename: 'chart.png', content_type: 'image/png', size_bytes: 2048 }),
  makeArtefactFile({ id: 'f2', filename: 'cv.pdf', content_type: 'application/pdf', size_bytes: 1_234_567 }),
]

function setup() {
  mockSignedIn()
  const onInsert = vi.fn()
  const deleted: string[] = []
  server.use(
    http.delete(api('/artefacts/a1/files/:fid'), ({ params }) => {
      deleted.push(params.fid as string)
      return new HttpResponse(null, { status: 204 })
    }),
  )
  const view = renderPage(<ArtefactFiles artefact={makeArtefact({ id: 'a1', files })} onInsert={onInsert} />)
  return { ...view, onInsert, deleted }
}

describe('ArtefactFiles', () => {
  it('lists files with sizes and download links', () => {
    setup()
    const row = screen.getByRole('listitem', { name: 'cv.pdf' })
    expect(within(row).getByText('1.2 MB')).toBeInTheDocument()
    expect(within(row).getByRole('link', { name: 'Download cv.pdf' })).toHaveAttribute(
      'href',
      '/api/artefacts/a1/files/f2/content',
    )
  })

  it('inserts images as images and other files as links', async () => {
    const { user, onInsert } = setup()
    await user.click(screen.getByRole('button', { name: 'Insert chart.png' }))
    await user.click(screen.getByRole('button', { name: 'Insert cv.pdf' }))
    expect(onInsert.mock.calls).toEqual([['![chart.png](file:f1)'], ['[cv.pdf](file:f2)']])
  })

  it('deletes a file after confirming', async () => {
    const { user, deleted } = setup()
    await user.click(screen.getByRole('button', { name: 'Delete cv.pdf' }))
    const dialog = screen.getByRole('dialog', { name: 'Delete cv.pdf?' })
    await user.click(within(dialog).getByRole('button', { name: 'Delete' }))
    await vi.waitFor(() => expect(deleted).toEqual(['f2']))
  })
})
