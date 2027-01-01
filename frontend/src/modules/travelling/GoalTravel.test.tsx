import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { useEffect } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'
import type { GoalSaver } from '@/modules/types'

import { GoalTravel } from './GoalTravel'
import { GoalTravelFields } from './GoalTravelFields'
import { LISBON, makePlaceHit, makeTrip } from './testing'

const portugal = makeTrip({ title: 'Portugal' })
const spain = makeTrip({ title: 'Spain' })

function Harness({ goalId, onSaver }: { goalId?: string; onSaver: (s: GoalSaver | null) => void }) {
  useEffect(() => () => onSaver(null), [onSaver])
  return (
    <GoalTravelFields
      goalId={goalId}
      registerSave={(save) => {
        onSaver(save)
        return () => onSaver(null)
      }}
    />
  )
}

function setup(goalId?: string, travel = { place: null as typeof LISBON | null, trips: [] as { id: string; title: string; start_date: string; end_date: string }[] }) {
  mockSignedIn()
  const puts: { url: string; body: unknown }[] = []
  server.use(
    http.get(api('/travelling/trips'), () => HttpResponse.json([portugal, spain])),
    http.get(api('/travelling/goals/:id'), () => HttpResponse.json(travel)),
    http.put(api('/travelling/goals/:id'), async ({ request, params }) => {
      puts.push({ url: `/travelling/goals/${String(params.id)}`, body: await request.json() })
      return HttpResponse.json(travel)
    }),
    http.get(api('/travelling/places'), () => HttpResponse.json([makePlaceHit()])),
  )
  let saver: GoalSaver | null = null
  const view = renderPage(<Harness goalId={goalId} onSaver={(s) => (saver = s)} />)
  return { ...view, puts, save: (id: string) => saver!(id), hasSaver: () => saver !== null }
}

describe('GoalTravelFields (goal dialog section)', () => {
  it('saves a place and trips for a new goal once it exists', async () => {
    const { user, puts, save } = setup()
    const section = screen.getByRole('group', { name: 'Travel' })
    await user.type(within(section).getByRole('combobox', { name: 'Goal place' }), 'lis')
    await user.click(await within(section).findByRole('option', { name: 'Lisbon, Portugal' }))
    await user.click(await within(section).findByRole('checkbox', { name: 'Portugal' }))
    await save('new-goal')
    expect(puts).toEqual([
      { url: '/travelling/goals/new-goal', body: { place: LISBON, trip_ids: [portugal.id] } },
    ])
  })

  it('sends nothing for a new goal left without travel details', async () => {
    const { puts, save, hasSaver } = setup()
    await screen.findByRole('checkbox', { name: 'Portugal' })
    expect(hasSaver()).toBe(true)
    await save('new-goal')
    expect(puts).toEqual([])
  })

  it('prefills an existing goal and saves changes', async () => {
    const { user, puts, save } = setup('g1', {
      place: LISBON,
      trips: [{ id: portugal.id, title: 'Portugal', start_date: portugal.start_date, end_date: portugal.end_date }],
    })
    const section = screen.getByRole('group', { name: 'Travel' })
    await vi.waitFor(() => expect(within(section).getByRole('combobox', { name: 'Goal place' })).toHaveValue('Lisbon, PT'))
    await vi.waitFor(() => expect(within(section).getByRole('checkbox', { name: 'Portugal' })).toBeChecked())
    await user.click(within(section).getByRole('checkbox', { name: 'Portugal' }))
    await user.click(within(section).getByRole('checkbox', { name: 'Spain' }))
    await user.click(within(section).getByRole('button', { name: 'Clear place' }))
    await save('g1')
    expect(puts).toEqual([{ url: '/travelling/goals/g1', body: { place: null, trip_ids: [spain.id] } }])
  })

  it('reports a failed save by rejecting', async () => {
    const { user, save } = setup()
    server.use(http.put(api('/travelling/goals/:id'), () => HttpResponse.json({}, { status: 500 })))
    await user.click(await screen.findByRole('checkbox', { name: 'Spain' }))
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => {})
    await expect(save('g2')).rejects.toThrow()
    expect(warn).toHaveBeenCalledWith('travelling: goal travel not saved', { goalId: 'g2' })
    warn.mockRestore()
  })
})

describe('GoalTravel (goal detail panel)', () => {
  it("shows the goal's place and trips with links", async () => {
    mockSignedIn()
    server.use(
      http.get(api('/travelling/goals/:id'), () =>
        HttpResponse.json({
          place: LISBON,
          trips: [{ id: portugal.id, title: 'Portugal', start_date: '2026-05-03', end_date: '2026-05-09' }],
        }),
      ),
    )
    renderPage(<GoalTravel goalId="g1" />)
    const panel = await screen.findByRole('region', { name: 'Travel' })
    expect(panel).toHaveTextContent('Lisbon, PT')
    expect(within(panel).getByRole('link', { name: 'Portugal' })).toHaveAttribute('href', `/travelling?trip=${portugal.id}`)
  })

  it('stays hidden when the goal has no travel details', async () => {
    mockSignedIn()
    let asked = false
    server.use(
      http.get(api('/travelling/goals/:id'), () => {
        asked = true
        return HttpResponse.json({ place: null, trips: [] })
      }),
    )
    renderPage(<GoalTravel goalId="g1" />)
    await vi.waitFor(() => expect(asked).toBe(true))
    expect(screen.queryByRole('region', { name: 'Travel' })).not.toBeInTheDocument()
  })
})
