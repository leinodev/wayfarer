import { act, screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { api as callApi } from '@/api/client'
import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { billing } from './fixtures'
import { PlanLimitDialog } from './PlanLimitDialog'

describe('PlanLimitDialog', () => {
  it('opens with the reason whenever any request hits a plan limit', async () => {
    mockSignedIn()
    server.use(
      http.get(api('/billing'), () => HttpResponse.json(billing({ plan: 'free' }))),
      http.post(api('/goals'), () =>
        HttpResponse.json(
          {
            error: {
              code: 'plan_limit',
              message: 'The Free plan has room for 10 open goals. Upgrade to Plus for unlimited goals.',
              details: { limit: 'open_goals', max: 10 },
            },
          },
          { status: 402 },
        ),
      ),
    )
    renderPage(<PlanLimitDialog />)
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument()
    await act(async () => {
      await callApi('/goals', { method: 'POST', json: {} }).catch(() => undefined)
    })
    const dialog = await screen.findByRole('dialog', { name: 'Upgrade to Plus' })
    expect(dialog).toHaveTextContent('The Free plan has room for 10 open goals.')
  })
})
