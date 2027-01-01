import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api, apiError, server } from '@/test/server'
import { renderRoutes } from '@/test/utils'

import { UnsubscribePage } from './UnsubscribePage'

function setup(respond: () => Response) {
  const tokens: (string | null)[] = []
  server.use(
    http.post(api('/notifications/unsubscribe'), ({ request }) => {
      tokens.push(new URL(request.url).searchParams.get('token'))
      return respond()
    }),
  )
  const view = renderRoutes([{ path: '/unsubscribe', element: <UnsubscribePage /> }], '/unsubscribe')
  // Emailed links carry the token in the fragment, which never reaches a server log.
  void view.router.navigate('/unsubscribe#token=abc.def')
  return { ...view, tokens }
}

describe('UnsubscribePage', () => {
  it('unsubscribes only when asked, with the token from the link', async () => {
    const { user, tokens } = setup(() => HttpResponse.json({ status: 'ok' }))
    await user.click(await screen.findByRole('button', { name: 'Unsubscribe' }))
    expect(await screen.findByText(/you won't get reminder emails any more/i)).toBeInTheDocument()
    expect(tokens).toEqual(['abc.def'])
    expect(screen.getByRole('link', { name: /notification settings/i })).toHaveAttribute('href', '/settings')
  })

  it('says when the link is broken', async () => {
    const { user } = setup(() => apiError(400, 'invalid_token', 'bad'))
    await user.click(await screen.findByRole('button', { name: 'Unsubscribe' }))
    expect(await screen.findByRole('alert')).toHaveTextContent(/this link doesn't work/i)
  })
})
