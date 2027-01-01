import { QueryClient } from '@tanstack/react-query'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { makeArtefactFile } from '@/test/fixtures'
import { api, apiError, server } from '@/test/server'

import { fileUrl, invalidateArtefactViews, mimeOf, uploadFile } from './api'

const S3 = 'http://s3.test/wayfarer'
// The bucket's CORS rule (ensure_bucket) allows the app origin; jsdom enforces it like a browser.
const CORS = { 'Access-Control-Allow-Origin': '*' }

type Seen = { step: string; body?: unknown }

function mockUpload({ s3Status = 204 } = {}) {
  const seen: Seen[] = []
  const pending = makeArtefactFile({ id: 'f1', status: 'pending' })
  server.use(
    http.post(api('/artefacts/a1/files'), async ({ request }) => {
      seen.push({ step: 'request', body: await request.json() })
      return HttpResponse.json(
        { file: pending, upload: { url: S3, fields: { key: 'users/u/artefacts/a1/f1', policy: 'p', 'Content-Type': 'text/markdown' } } },
        { status: 201 },
      )
    }),
    http.post(S3, async ({ request }) => {
      const form = await request.formData()
      seen.push({ step: 's3', body: [...form.keys()] })
      return new HttpResponse(null, { status: s3Status, headers: CORS })
    }),
    http.post(api('/artefacts/a1/files/f1/complete'), () => {
      seen.push({ step: 'complete' })
      return HttpResponse.json({ ...pending, status: 'ready' })
    }),
  )
  return seen
}

describe('uploadFile', () => {
  it('requests a slot, posts the form to storage, then completes', async () => {
    const seen = mockUpload()
    const file = new File(['# hi'], 'notes.md', { type: '' })
    const done = await uploadFile('a1', file)
    expect(done.status).toBe('ready')
    expect(seen.map((s) => s.step)).toEqual(['request', 's3', 'complete'])
    expect(seen[0].body).toEqual({ filename: 'notes.md', content_type: 'text/markdown', size_bytes: 4 })
    // Storage reads the policy fields before the file, so the file must come last.
    expect(seen[1].body).toEqual(['key', 'policy', 'Content-Type', 'file'])
  })

  it('never completes when storage rejects the upload', async () => {
    const seen = mockUpload({ s3Status: 403 })
    await expect(uploadFile('a1', new File(['x'], 'cv.pdf', { type: 'application/pdf' }))).rejects.toThrow('Upload failed')
    expect(seen.map((s) => s.step)).toEqual(['request', 's3'])
  })

  it('surfaces the API error when the slot is refused', async () => {
    server.use(http.post(api('/artefacts/a1/files'), () => apiError(422, 'validation_error', 'That file type is not allowed')))
    await expect(uploadFile('a1', new File(['x'], 'x.exe', { type: 'application/x-msdownload' }))).rejects.toThrow(
      'That file type is not allowed',
    )
  })
})

describe('mimeOf', () => {
  it('keeps the browser type and fills in common text types by extension', () => {
    expect(mimeOf(new File([''], 'a.png', { type: 'image/png' }))).toBe('image/png')
    expect(mimeOf(new File([''], 'A.MD'))).toBe('text/markdown')
    expect(mimeOf(new File([''], 'data.csv'))).toBe('text/csv')
    expect(mimeOf(new File([''], 'log.txt'))).toBe('text/plain')
    expect(mimeOf(new File([''], 'x.json'))).toBe('application/json')
    expect(mimeOf(new File([''], 'noext'))).toBe('application/octet-stream')
  })
})

describe('fileUrl', () => {
  it('points at the API download route', () => {
    expect(fileUrl('a1', 'f1')).toBe('/api/artefacts/a1/files/f1/content')
  })
})

describe('invalidateArtefactViews', () => {
  it('refreshes artefacts, the graph, the calendar and the goal', () => {
    const qc = new QueryClient()
    const spy = vi.spyOn(qc, 'invalidateQueries')
    invalidateArtefactViews(qc, { goalId: 'g1' })
    const calls = spy.mock.calls.map(([f]) => f)
    for (const key of [['artefacts'], ['artefact'], ['graph'], ['calendar'], ['goal', 'g1']]) {
      expect(calls).toContainEqual({ queryKey: key })
    }
  })
})
