import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { makeGoal } from '@/test/fixtures'
import { api, mockSignedIn, server } from '@/test/server'
import { renderRoutes } from '@/test/utils'

import { globeOf, LISBON, makeTrip } from './testing'
import { TravellingPage } from './TravellingPage'

const goal = makeGoal({ title: 'Learn Portuguese' })

function setup(trips = [makeTrip({ title: 'Portugal', goals: [goal] })], extra: Partial<ReturnType<typeof globeOf>> = {}, path = '/travelling') {
  mockSignedIn()
  const seen: string[] = []
  server.use(
    http.get(api('/travelling/trips'), ({ request }) => {
      seen.push(`trips:${new URL(request.url).searchParams.get('window')}`)
      return HttpResponse.json(trips)
    }),
    http.get(api('/travelling/globe'), ({ request }) => {
      seen.push(`globe:${new URL(request.url).searchParams.get('window')}`)
      return HttpResponse.json(globeOf(trips, extra))
    }),
    http.get(api('/goals'), () => HttpResponse.json([goal])),
  )
  return { ...renderRoutes([{ path: '/travelling', element: <TravellingPage /> }], path), seen }
}

describe('TravellingPage', () => {
  it('lists trips of the period next to the globe', async () => {
    setup()
    expect(screen.getByRole('heading', { name: 'Travelling', level: 1 })).toBeInTheDocument()
    const list = await screen.findByRole('region', { name: 'Trips in this period' })
    const row = await within(list).findByRole('listitem', { name: 'Portugal' })
    expect(row).toHaveTextContent('Lisbon → Porto')
    expect(row).toHaveTextContent('1 goal')
    expect(row).toHaveTextContent(/May/)
    // jsdom has no WebGL: the list stays the way in.
    expect(screen.getByText(/needs WebGL/)).toBeInTheDocument()
    expect(screen.getByText('Places: GeoNames (CC BY 4.0) · Borders: Natural Earth')).toBeInTheDocument()
  })

  it('offers every period and refetches when it changes', async () => {
    const { user, seen } = setup()
    const select = screen.getByLabelText('Period')
    expect(select).toHaveValue('all')
    expect(within(select).getAllByRole('option').map((o) => o.textContent)).toEqual([
      'All time',
      'Last year',
      'Last 6 months',
      'Last 3 months',
      'Last month',
      'Last 2 weeks',
      'Last week',
      'Next week',
      'Next 2 weeks',
      'Next month',
      'Next 3 months',
      'Next 6 months',
      'Next year',
    ])
    await screen.findByRole('listitem', { name: 'Portugal' })
    await user.selectOptions(select, 'next_1m')
    await vi.waitFor(() => expect(seen).toContain('trips:next_1m'))
    expect(seen).toContain('globe:next_1m')
  })

  it('reads the period from the address', async () => {
    const { seen } = setup(undefined, {}, '/travelling?period=past_week')
    expect(screen.getByLabelText('Period')).toHaveValue('past_week')
    await vi.waitFor(() => expect(seen).toContain('trips:past_week'))
  })

  it('says when a period has no trips', async () => {
    setup([])
    expect(await screen.findByText('No trips in this period')).toBeInTheDocument()
  })

  it('ranks places by completed goals', async () => {
    setup(undefined, {
      goal_places: [{ place: LISBON, goals: 3, completed: 2 }],
      top_places: [
        { name: 'Lisbon', country_code: 'PT', completed: 2 },
        { name: 'Berlin', country_code: 'DE', completed: 1 },
      ],
    })
    const top = await screen.findByRole('region', { name: 'Most goals completed in' })
    const rows = await within(top).findAllByRole('listitem')
    expect(rows.map((r) => r.textContent)).toEqual(['LisbonPT2', 'BerlinDE1'])
  })

  it('invites pinning goals when none are done yet', async () => {
    setup()
    expect(await screen.findByText(/Give a goal a place/)).toBeInTheDocument()
  })

  it('deletes a trip after confirming', async () => {
    const trip = makeTrip({ title: 'Portugal' })
    const { user } = setup([trip])
    let deleted = ''
    server.use(
      http.delete(api('/travelling/trips/:id'), ({ params }) => {
        deleted = String(params.id)
        return new HttpResponse(null, { status: 204 })
      }),
    )
    await user.click(await screen.findByRole('button', { name: 'Delete Portugal' }))
    const confirm = screen.getByRole('dialog', { name: 'Delete Portugal?' })
    await user.click(within(confirm).getByRole('button', { name: 'Delete' }))
    await vi.waitFor(() => expect(deleted).toBe(trip.id))
  })

  it('opens a trip named in the address for editing', async () => {
    const trip = makeTrip({ title: 'Portugal' })
    setup([trip], {}, `/travelling?trip=${trip.id}`)
    const dialog = await screen.findByRole('dialog', { name: 'Edit trip' })
    expect(within(dialog).getByLabelText('Title')).toHaveValue('Portugal')
  })

  it('selects a trip from the list and opens it for editing', async () => {
    const trip = makeTrip({ title: 'Portugal' })
    const { user } = setup([trip])
    const row = await screen.findByRole('listitem', { name: 'Portugal' })
    await user.click(within(row).getByRole('button', { name: /Lisbon → Porto/ }))
    expect(row).toHaveAttribute('aria-current', 'true')
    await user.click(within(row).getByRole('button', { name: 'Edit Portugal' }))
    const dialog = await screen.findByRole('dialog', { name: 'Edit trip' })
    await user.click(within(dialog).getByRole('button', { name: 'Cancel' }))
    expect(screen.queryByRole('dialog', { name: 'Edit trip' })).not.toBeInTheDocument()
  })

  it('opens a new trip dialog and switches the globe layer', async () => {
    const { user } = setup()
    await user.click(screen.getByRole('button', { name: 'New trip' }))
    expect(screen.getByRole('dialog', { name: 'New trip' })).toBeInTheDocument()
    await user.click(within(screen.getByRole('dialog', { name: 'New trip' })).getByRole('button', { name: 'Cancel' }))
    await user.click(screen.getByRole('radio', { name: 'Goal places' }))
    expect(screen.getByRole('radio', { name: 'Goal places' })).toBeChecked()
  })
})
