import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { makeGoal } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { LISBON, makePlaceHit, makeStop, makeTrip, MILAN, PORTO } from './testing'
import { TripDialog } from './TripDialog'

const goal = makeGoal({ title: 'Learn Portuguese' })
const other = makeGoal({ title: 'Surf' })

function setup(trip?: ReturnType<typeof makeTrip>) {
  mockSignedIn()
  const sent: { method: string; url: string; body: unknown }[] = []
  server.use(
    http.get(api('/goals'), () => HttpResponse.json([goal, other])),
    http.get(api('/travelling/places'), ({ request }) => {
      const q = new URL(request.url).searchParams.get('q') ?? ''
      const hits = [
        makePlaceHit(),
        makePlaceHit({ geoname_id: 2735943, name: 'Porto', lat: PORTO.lat, lon: PORTO.lon }),
        makePlaceHit({ geoname_id: 3173435, name: 'Milan', country_code: 'IT', country_name: 'Italy', lat: MILAN.lat, lon: MILAN.lon }),
      ]
      return HttpResponse.json(hits.filter((h) => h.name.toLowerCase().startsWith(q.toLowerCase())))
    }),
    http.post(api('/travelling/trips'), async ({ request }) => {
      sent.push({ method: 'POST', url: '/travelling/trips', body: await request.json() })
      return HttpResponse.json(makeTrip(), { status: 201 })
    }),
    http.patch(api('/travelling/trips/:id'), async ({ request, params }) => {
      sent.push({ method: 'PATCH', url: `/travelling/trips/${String(params.id)}`, body: await request.json() })
      return HttpResponse.json(trip)
    }),
  )
  const onClose = vi.fn()
  return { ...renderPage(<TripDialog open trip={trip} onClose={onClose} />), sent, onClose }
}

async function choosePlace(user: ReturnType<typeof setup>['user'], stop: HTMLElement, typed: string, option: string) {
  await user.type(within(stop).getByRole('combobox', { name: 'Place' }), typed)
  await user.click(await within(stop).findByRole('option', { name: option }))
}

describe('TripDialog', () => {
  it('creates a route from searched places, with dates and goals', async () => {
    const { user, sent, onClose } = setup()
    const dialog = screen.getByRole('dialog', { name: 'New trip' })
    await user.type(within(dialog).getByLabelText('Title'), 'Portugal')
    await user.type(within(dialog).getByLabelText('From'), '2026-05-03')
    await user.type(within(dialog).getByLabelText('To'), '2026-05-09')

    const stops = within(dialog).getByRole('list', { name: 'Stops' })
    await choosePlace(user, within(stops).getByRole('listitem', { name: 'Stop 1' }), 'lis', 'Lisbon, Portugal')
    await user.type(within(stops).getByRole('listitem', { name: 'Stop 1' }).querySelector('input[type=date]')!, '2026-05-03')
    await user.click(within(dialog).getByRole('button', { name: 'Add stop' }))
    await choosePlace(user, within(stops).getByRole('listitem', { name: 'Stop 2' }), 'por', 'Porto, Portugal')

    await user.click(await within(dialog).findByRole('checkbox', { name: 'Learn Portuguese' }))
    await user.click(within(dialog).getByRole('button', { name: 'Create trip' }))

    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(sent).toEqual([
      {
        method: 'POST',
        url: '/travelling/trips',
        body: {
          title: 'Portugal',
          notes: null,
          start_date: '2026-05-03',
          end_date: '2026-05-09',
          departure: null,
          destination: null,
          stops: [
            { place: { ...LISBON }, arrive_on: '2026-05-03', depart_on: null },
            { place: { ...PORTO, country_code: 'PT' }, arrive_on: null, depart_on: null },
          ],
          goal_ids: [goal.id],
        },
      },
    ])
  })

  it('flies out from a departure and back to it by default', async () => {
    const { user, sent, onClose } = setup()
    const dialog = screen.getByRole('dialog', { name: 'New trip' })
    await user.type(within(dialog).getByLabelText('Title', { exact: true }), 'Dubai')
    await user.type(within(dialog).getByLabelText('From'), '2026-05-03')
    await user.type(within(dialog).getByLabelText('To'), '2026-05-09')
    expect(within(dialog).queryByRole('checkbox', { name: 'Return to departure' })).not.toBeInTheDocument()
    await user.type(within(dialog).getByRole('combobox', { name: 'Departure' }), 'mil')
    await user.click(await within(dialog).findByRole('option', { name: 'Milan, Italy' }))
    expect(within(dialog).getByRole('checkbox', { name: 'Return to departure' })).toBeChecked()
    expect(within(dialog).queryByRole('combobox', { name: 'Final destination' })).not.toBeInTheDocument()
    const stops = within(dialog).getByRole('list', { name: 'Stops' })
    await choosePlace(user, within(stops).getByRole('listitem', { name: 'Stop 1' }), 'lis', 'Lisbon, Portugal')
    await user.click(within(dialog).getByRole('button', { name: 'Create trip' }))

    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    const milan = { name: 'Milan', country_code: 'IT', lat: MILAN.lat, lon: MILAN.lon, geoname_id: 3173435 }
    expect(sent[0].body).toMatchObject({ departure: milan, destination: milan })
  })

  it('ends a one-way trip somewhere else', async () => {
    const { user, sent, onClose } = setup()
    const dialog = screen.getByRole('dialog', { name: 'New trip' })
    await user.type(within(dialog).getByLabelText('Title', { exact: true }), 'Move')
    await user.type(within(dialog).getByLabelText('From'), '2026-05-03')
    await user.type(within(dialog).getByLabelText('To'), '2026-05-09')
    await user.type(within(dialog).getByRole('combobox', { name: 'Departure' }), 'mil')
    await user.click(await within(dialog).findByRole('option', { name: 'Milan, Italy' }))
    await user.click(within(dialog).getByRole('checkbox', { name: 'Return to departure' }))
    await user.type(within(dialog).getByRole('combobox', { name: 'Final destination' }), 'por')
    await user.click(await within(dialog).findByRole('option', { name: 'Porto, Portugal' }))
    const stops = within(dialog).getByRole('list', { name: 'Stops' })
    await choosePlace(user, within(stops).getByRole('listitem', { name: 'Stop 1' }), 'lis', 'Lisbon, Portugal')
    await user.click(within(dialog).getByRole('button', { name: 'Create trip' }))

    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(sent[0].body).toMatchObject({ departure: { name: 'Milan' }, destination: { name: 'Porto' } })
  })

  it('prefills the departure and a different final destination', async () => {
    setup(makeTrip({ departure: MILAN, destination: PORTO }))
    const dialog = screen.getByRole('dialog', { name: 'Edit trip' })
    expect(within(dialog).getByRole('combobox', { name: 'Departure' })).toHaveValue('Milan, IT')
    expect(within(dialog).getByRole('checkbox', { name: 'Return to departure' })).not.toBeChecked()
    expect(within(dialog).getByRole('combobox', { name: 'Final destination' })).toHaveValue('Porto, PT')
  })

  it('prefills a round trip with the return box ticked', async () => {
    setup(makeTrip({ departure: MILAN, destination: { ...MILAN } }))
    const dialog = screen.getByRole('dialog', { name: 'Edit trip' })
    expect(within(dialog).getByRole('checkbox', { name: 'Return to departure' })).toBeChecked()
  })

  it('reorders and removes stops', async () => {
    const trip = makeTrip({ stops: [makeStop({ place: LISBON }, 0), makeStop({ place: PORTO }, 1)] })
    const { user, sent } = setup(trip)
    const dialog = screen.getByRole('dialog', { name: 'Edit trip' })
    const stops = within(dialog).getByRole('list', { name: 'Stops' })
    expect(within(within(stops).getByRole('listitem', { name: 'Stop 1' })).getByRole('combobox')).toHaveValue('Lisbon, PT')
    await user.click(within(dialog).getByRole('button', { name: 'Move stop 2 up' }))
    expect(within(within(stops).getByRole('listitem', { name: 'Stop 1' })).getByRole('combobox')).toHaveValue('Porto, PT')
    await user.click(within(dialog).getByRole('button', { name: 'Remove stop 2' }))
    expect(within(stops).queryByRole('listitem', { name: 'Stop 2' })).not.toBeInTheDocument()
    expect(within(dialog).getByRole('button', { name: 'Move stop 1 up' })).toBeDisabled()
    await user.click(within(dialog).getByRole('button', { name: 'Save changes' }))
    await vi.waitFor(() => expect(sent).toHaveLength(1))
    expect((sent[0].body as { stops: { place: { name: string } }[] }).stops.map((s) => s.place.name)).toEqual(['Porto'])
  })

  it('takes a place by coordinates when it is not in the list', async () => {
    const { user, sent, onClose } = setup()
    const dialog = screen.getByRole('dialog', { name: 'New trip' })
    await user.type(within(dialog).getByLabelText('Title'), 'Camp')
    await user.type(within(dialog).getByLabelText('From'), '2026-07-01')
    await user.type(within(dialog).getByLabelText('To'), '2026-07-02')
    const stop = within(dialog).getByRole('listitem', { name: 'Stop 1' })
    await user.click(within(stop).getByRole('button', { name: 'Enter coordinates' }))
    await user.type(within(stop).getByLabelText('Place name'), 'Base camp')
    await user.type(within(stop).getByLabelText('Latitude'), '27.98')
    await user.type(within(stop).getByLabelText('Longitude'), '86.92')
    await user.click(within(dialog).getByRole('button', { name: 'Create trip' }))
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect((sent[0].body as { stops: unknown[] }).stops[0]).toEqual({
      place: { name: 'Base camp', country_code: null, lat: 27.98, lon: 86.92, geoname_id: null },
      arrive_on: null,
      depart_on: null,
    })
  })

  it('checks the form before sending', async () => {
    const { user, sent } = setup()
    const dialog = screen.getByRole('dialog', { name: 'New trip' })
    await user.type(within(dialog).getByLabelText('From'), '2026-05-09')
    await user.type(within(dialog).getByLabelText('To'), '2026-05-03')
    await user.click(within(dialog).getByRole('button', { name: 'Create trip' }))
    expect(await within(dialog).findByText('Give the trip a title')).toBeInTheDocument()
    expect(within(dialog).getByText("The trip can't end before it starts")).toBeInTheDocument()
    expect(within(dialog).getByText('Choose a place')).toBeInTheDocument()
    expect(sent).toEqual([])
  })

  it("shows the server's error on the stop field it belongs to", async () => {
    const { user } = setup()
    server.use(
      http.post(api('/travelling/trips'), () =>
        apiError(422, 'validation_error', 'Invalid trip', [
          { loc: ['body', 'stops', 0, 'arrive_on'], msg: "Must be within the trip's dates", type: 'value_error' },
        ]),
      ),
    )
    const dialog = screen.getByRole('dialog', { name: 'New trip' })
    await user.type(within(dialog).getByLabelText('Title'), 'Portugal')
    await user.type(within(dialog).getByLabelText('From'), '2026-05-03')
    await user.type(within(dialog).getByLabelText('To'), '2026-05-09')
    const stop = within(dialog).getByRole('listitem', { name: 'Stop 1' })
    await choosePlace(user, stop, 'lis', 'Lisbon, Portugal')
    await user.click(within(dialog).getByRole('button', { name: 'Create trip' }))
    expect(await within(stop).findByText("Must be within the trip's dates")).toBeInTheDocument()
  })

  it('prefills an existing trip', async () => {
    const trip = makeTrip({ title: 'Portugal', notes: 'Surf', goals: [goal] })
    setup(trip)
    const dialog = screen.getByRole('dialog', { name: 'Edit trip' })
    expect(within(dialog).getByLabelText('Title')).toHaveValue('Portugal')
    expect(within(dialog).getByLabelText('From')).toHaveValue('2026-05-03')
    expect(within(dialog).getByLabelText('Notes')).toHaveValue('Surf')
    expect(await within(dialog).findByRole('checkbox', { name: 'Learn Portuguese' })).toBeChecked()
    expect(within(dialog).getByRole('checkbox', { name: 'Surf' })).not.toBeChecked()
  })
})
