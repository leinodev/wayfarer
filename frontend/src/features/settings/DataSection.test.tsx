import { screen, waitFor, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api, apiError, mockSignedIn, server, testUser } from '@/test/server'
import { renderPage } from '@/test/utils'

import { DataSection } from './DataSection'

// Storage answers the browser cross-origin, so (like the real bucket) it must allow the app's origin.
const CORS = { 'Access-Control-Allow-Origin': '*' }
const EXPORT_ID = '00000000-0000-4000-8000-0000000000e1'
const IMPORT_ID = '00000000-0000-4000-8000-0000000000a1'

function exportRow(status: string, extra: Record<string, unknown> = {}) {
  return {
    id: EXPORT_ID,
    status,
    size_bytes: status === 'ready' ? 2048 : null,
    created_at: '2026-12-01T10:00:00Z',
    finished_at: status === 'ready' ? '2026-12-01T10:01:00Z' : null,
    expires_at: status === 'ready' ? '2099-12-02T10:01:00Z' : null,
    ...extra,
  }
}

function setup(exports: unknown[] = [], path = '/settings') {
  mockSignedIn(testUser)
  server.use(http.get(api('/users/me/exports'), () => HttpResponse.json(exports)))
  const view = renderPage(<DataSection />, path.split('?')[0])
  return view
}

async function region() {
  return screen.findByRole('region', { name: 'Your data' })
}

describe('DataSection: download my data', () => {
  it('asks for an export and says an email will follow', async () => {
    let asked = false
    server.use(
      http.post(api('/users/me/exports'), () => {
        asked = true
        return HttpResponse.json(exportRow('pending'), { status: 202 })
      }),
    )
    const { user } = setup()
    const section = await region()
    await user.click(within(section).getByRole('button', { name: 'Download my data' }))
    expect(asked).toBe(true)
    expect(await within(section).findByText(/we'll email you/i)).toBeInTheDocument()
  })

  it('explains the once-a-day limit', async () => {
    server.use(
      http.post(api('/users/me/exports'), () =>
        apiError(429, 'export_limited', 'You can download your data once a day. Try again later.', {
          retry_after: 3600,
        }),
      ),
    )
    const { user } = setup()
    const section = await region()
    await user.click(within(section).getByRole('button', { name: 'Download my data' }))
    expect(await within(section).findByRole('alert')).toHaveTextContent(/once a day/)
  })

  it('shows a preparing export without offering a second one', async () => {
    setup([exportRow('running')])
    const section = await region()
    expect(await within(section).findByText(/preparing/i)).toBeInTheDocument()
    expect(within(section).queryByRole('button', { name: 'Download my data' })).toBeDisabled()
  })

  it('downloads a ready export through a fresh link', async () => {
    const assign = vi.fn()
    vi.stubGlobal('location', { ...window.location, assign })
    server.use(
      http.get(api(`/users/me/exports/${EXPORT_ID}/download`), () =>
        HttpResponse.json({ url: 'https://storage.test/export.zip?sig=1' }),
      ),
    )
    const { user } = setup([exportRow('ready')])
    const section = await region()
    await user.click(await within(section).findByRole('button', { name: /download zip/i }))
    await waitFor(() => expect(assign).toHaveBeenCalledWith('https://storage.test/export.zip?sig=1'))
    vi.unstubAllGlobals()
  })
})

describe('DataSection: import an export', () => {
  it('uploads the file, starts the import and reports the result', async () => {
    let uploaded: FormData | null = null
    let polls = 0
    server.use(
      http.post(api('/users/me/imports'), () =>
        HttpResponse.json(
          { id: IMPORT_ID, upload: { url: 'https://storage.test/upload', fields: { key: 'k', policy: 'p' } } },
          { status: 201 },
        ),
      ),
      http.post('https://storage.test/upload', async ({ request }) => {
        uploaded = await request.formData()
        return new HttpResponse(null, { status: 204, headers: CORS })
      }),
      http.post(api(`/users/me/imports/${IMPORT_ID}/start`), () =>
        HttpResponse.json(
          { id: IMPORT_ID, status: 'running', counts: {}, skipped: [], error_code: null, created_at: '', finished_at: null },
          { status: 202 },
        ),
      ),
      http.get(api(`/users/me/imports/${IMPORT_ID}`), () => {
        polls += 1
        return HttpResponse.json({
          id: IMPORT_ID,
          status: 'ready',
          counts: { goals: 3, check_ins: 2 },
          skipped: ['travelling'],
          error_code: null,
          created_at: '',
          finished_at: '',
        })
      }),
    )
    const { user } = setup()
    const section = await region()
    const file = new File(['PK'], 'wayfarer-export.zip', { type: 'application/zip' })
    await user.upload(within(section).getByLabelText('Import an export'), file)
    expect(await within(section).findByText(/imported 5 items/i)).toBeInTheDocument()
    expect(within(section).getByText(/travelling/)).toBeInTheDocument()
    expect(polls).toBeGreaterThan(0)
    const form = uploaded as FormData | null
    expect(form?.get('key')).toBe('k')
    expect((form?.get('file') as File | null)?.name).toBe('wayfarer-export.zip')
  })

  it('says imports only go into an empty account', async () => {
    server.use(
      http.post(api('/users/me/imports'), () =>
        apiError(409, 'account_not_empty', 'Your account already has data. Imports only go into an empty account.'),
      ),
    )
    const { user } = setup()
    const section = await region()
    await user.upload(
      within(section).getByLabelText('Import an export'),
      new File(['PK'], 'x.zip', { type: 'application/zip' }),
    )
    expect(await within(section).findByRole('alert')).toHaveTextContent(/empty account/)
  })

  it('explains a failed import', async () => {
    server.use(
      http.post(api('/users/me/imports'), () =>
        HttpResponse.json({ id: IMPORT_ID, upload: { url: 'https://storage.test/upload', fields: {} } }, { status: 201 }),
      ),
      http.post('https://storage.test/upload', () => new HttpResponse(null, { status: 204, headers: CORS })),
      http.post(api(`/users/me/imports/${IMPORT_ID}/start`), () =>
        HttpResponse.json(
          { id: IMPORT_ID, status: 'running', counts: {}, skipped: [], error_code: null, created_at: '', finished_at: null },
          { status: 202 },
        ),
      ),
      http.get(api(`/users/me/imports/${IMPORT_ID}`), () =>
        HttpResponse.json({
          id: IMPORT_ID,
          status: 'failed',
          counts: {},
          skipped: [],
          error_code: 'invalid_file',
          created_at: '',
          finished_at: '',
        }),
      ),
    )
    const { user } = setup()
    const section = await region()
    await user.upload(
      within(section).getByLabelText('Import an export'),
      new File(['no'], 'x.zip', { type: 'application/zip' }),
    )
    expect(await within(section).findByRole('alert')).toHaveTextContent(/isn't a Wayfarer export/)
  })
})
