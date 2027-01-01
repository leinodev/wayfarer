import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { makeCalendar, makeGroup } from '@/test/fixtures'
import { api, mockSignedIn, server } from '@/test/server'
import { renderRoutes } from '@/test/utils'

import { CalendarPage } from './CalendarPage'

const layer = vi.hoisted(() => ({ fail: false, calls: [] as string[] }))

vi.mock('@/modules/registry', async () => {
  const { Puzzle } = await import('lucide-react')
  return {
    MODULE_REGISTRY: {
      fake: {
        label: 'Fake',
        path: '/fake',
        icon: Puzzle,
        load: async () => ({
          default: {
            Page: () => null,
            calendarLayer: {
              label: 'Money',
              fetch: async (from: string, to: string) => {
                layer.calls.push(`${from}..${to}`)
                if (layer.fail) throw new Error('down')
                return [{ id: 'rent', date: '2026-11-05', label: 'Rent', tone: 'expense', status: 'upcoming' }]
              },
            },
          },
        }),
      },
    },
  }
})

function setup(modules: { id: string; label: string }[], path = '/calendar?date=2026-11-07') {
  mockSignedIn()
  server.use(
    http.get(api('/modules'), () => HttpResponse.json(modules)),
    http.get(api('/groups'), () => HttpResponse.json([makeGroup({ id: 'study', name: 'Study' })])),
    http.get(api('/calendar'), () => HttpResponse.json(makeCalendar())),
  )
  return renderRoutes([{ path: '/calendar', element: <CalendarPage /> }], path)
}

describe('calendar layers', () => {
  it('has no layer controls without modules', async () => {
    setup([])
    await screen.findByRole('heading', { name: 'November 2026' })
    expect(screen.queryByRole('group', { name: 'Layers' })).not.toBeInTheDocument()
  })

  it('toggles a module layer into the URL and draws its entries', async () => {
    layer.fail = false
    const { user, router } = setup([{ id: 'fake', label: 'Fake' }])
    const group = await screen.findByRole('group', { name: 'Layers' })
    const toggle = within(group).getByRole('button', { name: 'Money' })
    expect(toggle).toHaveAttribute('aria-pressed', 'false')
    expect(screen.queryByText('Rent')).not.toBeInTheDocument()
    await user.click(toggle)
    expect(router.state.location.search).toContain('layers=fake')
    expect(await screen.findByText('Rent')).toBeInTheDocument()
    expect(layer.calls).toContain('2026-10-26..2026-12-06')
  })

  it('says when a layer could not load', async () => {
    layer.fail = true
    setup([{ id: 'fake', label: 'Fake' }], '/calendar?date=2026-11-07&layers=fake')
    expect(await screen.findByText("Money layer couldn't load.")).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'November 2026' })).toBeInTheDocument()
  })

  it('ignores layers of modules that are off', async () => {
    setup([], '/calendar?date=2026-11-07&layers=fake')
    await screen.findByRole('heading', { name: 'November 2026' })
    expect(screen.queryByText('Rent')).not.toBeInTheDocument()
  })
})
