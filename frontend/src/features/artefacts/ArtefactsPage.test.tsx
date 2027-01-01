import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { makeArtefactSummary, makeGroup, makeRef, type ArtefactSummary } from '@/test/fixtures'
import { api, mockSignedIn, server } from '@/test/server'
import { renderRoutes } from '@/test/utils'

import { ArtefactsPage } from './ArtefactsPage'

function setup(items: ArtefactSummary[], path = '/artefacts') {
  mockSignedIn()
  const requests: string[] = []
  server.use(
    http.get(api('/groups'), () => HttpResponse.json([makeGroup({ id: 'study', name: 'Study' })])),
    http.get(api('/artefacts'), ({ request }) => {
      requests.push(new URL(request.url).search)
      return HttpResponse.json(items)
    }),
  )
  return { ...renderRoutes([{ path: '/artefacts', element: <ArtefactsPage /> }], path), requests }
}

const retro = makeArtefactSummary({
  id: 'a1',
  title: 'Week 4 retro',
  excerpt: 'What went well this week',
  file_count: 2,
  goal: makeRef({ title: 'ML course', group_id: 'study' }),
})

describe('ArtefactsPage', () => {
  it('lists artefacts with their goal, excerpt and files', async () => {
    setup([retro])
    expect(await screen.findByRole('link', { name: 'Week 4 retro' })).toHaveAttribute('href', '/artefacts/a1')
    expect(screen.getByText('What went well this week')).toBeInTheDocument()
    expect(screen.getByText('ML course')).toBeInTheDocument()
    expect(screen.getByText('2 files')).toBeInTheDocument()
  })

  it('searches by title and text', async () => {
    const { user, requests } = setup([retro])
    await screen.findByRole('link', { name: 'Week 4 retro' })
    await user.type(screen.getByRole('searchbox', { name: 'Search artefacts' }), 'retro')
    await vi.waitFor(() => expect(requests).toContain('?q=retro'))
  })

  it('shows only unattached artefacts', async () => {
    const { user, requests } = setup([retro])
    await screen.findByRole('link', { name: 'Week 4 retro' })
    await user.click(screen.getByRole('checkbox', { name: 'Unattached only' }))
    await vi.waitFor(() => expect(requests).toContain('?unattached=true'))
  })

  it('points to goals when there are none', async () => {
    setup([])
    expect(await screen.findByText('Artefacts live on goals. Open a goal and add one.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Go to goals' })).toHaveAttribute('href', '/goals')
  })
})
