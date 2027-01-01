import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, apiError, mockSignedIn, server, testUser } from '@/test/server'
import { Landing, renderRoutes } from '@/test/utils'

import { DeleteAccountSection } from './DeleteAccountSection'

function setup(user = testUser) {
  mockSignedIn(user)
  return renderRoutes(
    [
      { path: '/settings', element: <DeleteAccountSection user={user} /> },
      { path: '/login', element: <Landing name="login" /> },
    ],
    '/settings',
  )
}

describe('DeleteAccountSection', () => {
  it('asks for the password, then signs out to the login notice', async () => {
    let body: unknown
    server.use(
      http.post(api('/users/me/deletion'), async ({ request }) => {
        body = await request.json()
        return HttpResponse.json({ status: 'scheduled', purge_after: '2026-12-08T10:00:00Z' }, { status: 202 })
      }),
    )
    const { user, router } = setup()
    const section = await screen.findByRole('region', { name: 'Delete account' })
    await user.click(within(section).getByRole('button', { name: 'Delete my account' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).getByText(/7 days/)).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Password'), 'correct-horse-1')
    await user.click(within(dialog).getByRole('button', { name: 'Delete my account' }))
    expect(await screen.findByText('landed on login')).toBeInTheDocument()
    expect(router.state.location.search).toBe('?deletion=scheduled')
    expect(body).toEqual({ password: 'correct-horse-1' })
  })

  it('shows a wrong password on the field', async () => {
    server.use(
      http.post(api('/users/me/deletion'), () =>
        apiError(422, 'validation_error', 'Password is incorrect', [
          { loc: ['body', 'password'], msg: 'Password is incorrect' },
        ]),
      ),
    )
    const { user } = setup()
    const section = await screen.findByRole('region', { name: 'Delete account' })
    await user.click(within(section).getByRole('button', { name: 'Delete my account' }))
    const dialog = await screen.findByRole('dialog')
    await user.type(within(dialog).getByLabelText('Password'), 'wrong-password-1')
    await user.click(within(dialog).getByRole('button', { name: 'Delete my account' }))
    expect(await within(dialog).findByText('Password is incorrect')).toBeInTheDocument()
  })

  it('emails a confirmation link to accounts without a password', async () => {
    server.use(
      http.post(api('/users/me/deletion'), () => HttpResponse.json({ status: 'confirm_sent' }, { status: 202 })),
    )
    const { user } = setup({ ...testUser, has_password: false })
    const section = await screen.findByRole('region', { name: 'Delete account' })
    await user.click(within(section).getByRole('button', { name: 'Delete my account' }))
    const dialog = await screen.findByRole('dialog')
    expect(within(dialog).queryByLabelText('Password')).not.toBeInTheDocument()
    await user.click(within(dialog).getByRole('button', { name: 'Email me a link' }))
    expect(await within(dialog).findByText(/check your inbox/i)).toBeInTheDocument()
  })

  it('offers to cancel a scheduled deletion', async () => {
    const scheduled = { ...testUser, deletion_scheduled_for: '2026-12-08T10:00:00Z' }
    server.use(http.delete(api('/users/me/deletion'), () => HttpResponse.json(testUser)))
    const { user } = setup(scheduled)
    const section = await screen.findByRole('region', { name: 'Delete account' })
    expect(within(section).getByText(/8 December 2026/)).toBeInTheDocument()
    await user.click(within(section).getByRole('button', { name: 'Cancel deletion' }))
    expect(await within(section).findByText(/will not be deleted/i)).toBeInTheDocument()
  })
})
