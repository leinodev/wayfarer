import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage, renderRoutes } from '@/test/utils'

import { globeOf, makeTrip } from './testing'
import { TravellingPage } from './TravellingPage'
import { TripDialog } from './TripDialog'

// Another module extends trips through core's entity slots; travelling never knows which one.
const saved = vi.hoisted(() => ({ ids: [] as string[] }))

vi.mock('@/modules/registry', async () => {
  const { Puzzle } = await import('lucide-react')
  const { useEffect } = await import('react')
  function Section({
    kind,
    entityId,
    registerSave,
  }: {
    kind: string
    entityId?: string
    registerSave: (save: (id: string) => Promise<void>) => () => void
  }) {
    useEffect(
      () =>
        registerSave(async (id) => {
          saved.ids.push(id)
        }),
      [registerSave],
    )
    return kind === 'travelling.trip' ? <p>extra for {entityId ?? 'a new trip'}</p> : null
  }
  return {
    MODULE_REGISTRY: {
      other: {
        label: 'Other',
        path: '/other',
        icon: Puzzle,
        load: async () => ({
          default: {
            Page: () => null,
            EntityFormSection: Section,
            EntityPanel: ({ kind, entityId }: { kind: string; entityId: string }) =>
              kind === 'travelling.trip' ? <p>panel for {entityId}</p> : null,
          },
        }),
      },
    },
  }
})

function enableOther() {
  server.use(http.get(api('/modules'), () => HttpResponse.json([{ id: 'other', label: 'Other' }])))
}

describe('trips in other modules', () => {
  it("lets another module add to the trip form and saves it with the new trip's id", async () => {
    mockSignedIn()
    enableOther()
    const created = makeTrip({ title: 'Dubai' })
    server.use(
      http.get(api('/goals'), () => HttpResponse.json([])),
      http.post(api('/travelling/trips'), () => HttpResponse.json(created, { status: 201 })),
    )
    saved.ids = []
    const onClose = vi.fn()
    const { user } = renderPage(<TripDialog open onClose={onClose} />)
    const dialog = screen.getByRole('dialog', { name: 'New trip' })
    expect(await within(dialog).findByText('extra for a new trip')).toBeInTheDocument()
    await user.type(within(dialog).getByLabelText('Title', { exact: true }), 'Dubai')
    await user.type(within(dialog).getByLabelText('From'), '2026-05-03')
    await user.type(within(dialog).getByLabelText('To'), '2026-05-09')
    const stop = within(within(dialog).getByRole('list', { name: 'Stops' })).getByRole('listitem', { name: 'Stop 1' })
    await user.click(within(stop).getByRole('button', { name: 'Enter coordinates' }))
    await user.type(within(stop).getByLabelText('Place name'), 'Dubai')
    await user.type(within(stop).getByLabelText('Latitude'), '25.07')
    await user.type(within(stop).getByLabelText('Longitude'), '55.3')
    await user.click(within(dialog).getByRole('button', { name: 'Create trip' }))
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(saved.ids).toEqual([created.id])
  })

  it('passes the trip id when editing', async () => {
    mockSignedIn()
    enableOther()
    server.use(http.get(api('/goals'), () => HttpResponse.json([])))
    const trip = makeTrip()
    renderPage(<TripDialog open trip={trip} onClose={() => {}} />)
    expect(await screen.findByText(`extra for ${trip.id}`)).toBeInTheDocument()
  })

  it("shows another module's panel in each trip row", async () => {
    mockSignedIn()
    enableOther()
    const trip = makeTrip({ title: 'Dubai' })
    server.use(
      http.get(api('/travelling/trips'), () => HttpResponse.json([trip])),
      http.get(api('/travelling/globe'), () => HttpResponse.json(globeOf([trip]))),
      http.get(api('/goals'), () => HttpResponse.json([])),
    )
    renderRoutes([{ path: '/travelling', element: <TravellingPage /> }], '/travelling')
    const row = await screen.findByRole('listitem', { name: 'Dubai' })
    expect(await within(row).findByText(`panel for ${trip.id}`)).toBeInTheDocument()
  })
})
