import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, mockSignedIn, server, testUser } from '@/test/server'
import { renderPage } from '@/test/utils'

import { DeletionBanner } from './DeletionBanner'

describe('DeletionBanner', () => {
  it('is hidden when no deletion is scheduled', async () => {
    mockSignedIn(testUser)
    renderPage(<DeletionBanner />)
    await new Promise((r) => setTimeout(r, 20))
    expect(screen.queryByRole('status', { name: 'Account deletion' })).not.toBeInTheDocument()
  })

  it('shows the date and cancels', async () => {
    let user: typeof testUser = { ...testUser, deletion_scheduled_for: '2026-12-08T10:00:00Z' }
    server.use(
      http.get(api('/users/me'), () => HttpResponse.json(user)),
      http.delete(api('/users/me/deletion'), () => {
        user = { ...user, deletion_scheduled_for: null }
        return HttpResponse.json(user)
      }),
    )
    const view = renderPage(<DeletionBanner />)
    const banner = await screen.findByRole('status', { name: 'Account deletion' })
    expect(banner).toHaveTextContent('8 December 2026')
    await view.user.click(screen.getByRole('button', { name: 'Cancel deletion' }))
    await screen.findByText(/will not be deleted/i)
  })
})
