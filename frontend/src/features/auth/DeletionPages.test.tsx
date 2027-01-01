import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, apiError, mockSignedOut, server } from '@/test/server'
import { renderPage, renderRoutes } from '@/test/utils'

import { CancelDeletionPage, ConfirmDeletionPage } from './DeletionPages'
import { LoginPage } from './LoginPage'

describe('ConfirmDeletionPage', () => {
  it('confirms the deletion from the emailed link', async () => {
    let body: unknown
    server.use(
      http.post(api('/auth/deletion/confirm'), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ status: 'scheduled', purge_after: '2026-12-08T10:00:00Z' })
      }),
    )
    const { router } = renderPage(<ConfirmDeletionPage />, '/confirm-deletion')
    await router.navigate('/confirm-deletion#token=abc', { replace: true })
    expect(await screen.findByText(/8 December 2026/)).toBeInTheDocument()
    expect(body).toEqual({ token: 'abc' })
  })

  it('explains a used or expired link', async () => {
    server.use(
      http.post(api('/auth/deletion/confirm'), () => apiError(400, 'link_expired', 'This link has expired.')),
    )
    const { router } = renderPage(<ConfirmDeletionPage />, '/confirm-deletion')
    await router.navigate('/confirm-deletion#token=old', { replace: true })
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})

describe('CancelDeletionPage', () => {
  it('cancels the deletion from the emailed link', async () => {
    server.use(http.post(api('/auth/deletion/cancel'), () => HttpResponse.json({ status: 'cancelled' })))
    const { router } = renderPage(<CancelDeletionPage />, '/cancel-deletion')
    await router.navigate('/cancel-deletion#token=abc', { replace: true })
    expect(await screen.findByRole('heading', { name: /will not be deleted/i })).toBeInTheDocument()
  })

  it('explains a used link', async () => {
    server.use(
      http.post(api('/auth/deletion/cancel'), () => apiError(400, 'link_expired', 'This link has expired.')),
    )
    const { router } = renderPage(<CancelDeletionPage />, '/cancel-deletion')
    await router.navigate('/cancel-deletion#token=old', { replace: true })
    expect(await screen.findByRole('alert')).toBeInTheDocument()
  })
})

describe('LoginPage after scheduling a deletion', () => {
  it('says the account will be deleted and how to keep it', async () => {
    mockSignedOut()
    renderRoutes([{ path: '/login', element: <LoginPage /> }], '/login?deletion=scheduled')
    expect(await screen.findByRole('status')).toHaveTextContent(/will be deleted in 7 days/i)
  })
})
