import { screen, waitFor, within } from '@testing-library/react'
import { delay, http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { makeCheckin, type Checkin } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import { CheckinForm } from './CheckinForm'

const DAY = '2026-10-14'

function setup(existing: Checkin | null) {
  mockSignedIn()
  const puts: unknown[] = []
  server.use(
    http.get(api(`/checkins/${DAY}`), () =>
      existing ? HttpResponse.json(existing) : apiError(404, 'not_found', 'No check-in for that day'),
    ),
    http.put(api(`/checkins/${DAY}`), async ({ request }) => {
      const body = (await request.json()) as Partial<Checkin>
      puts.push(body)
      return HttpResponse.json({ ...makeCheckin(), ...body, checkin_date: DAY })
    }),
  )
  return { ...renderPage(<CheckinForm date={DAY} />), puts }
}

const radio = (group: string, value: string) =>
  within(screen.getByRole('group', { name: group })).getByRole('radio', { name: value })

/** Wait for the saved check-in to load into the form. */
const loaded = (group: string, value: string) => waitFor(() => expect(radio(group, value)).toBeChecked())

describe('CheckinForm', () => {
  it('keeps every rating when they are tapped faster than the server answers', async () => {
    mockSignedIn()
    // What the server stores: the last PUT it processed wins.
    let stored: Partial<Checkin> = {}
    const order: string[] = []
    let firstSeen = 0
    server.use(
      http.get(api(`/checkins/${DAY}`), () => apiError(404, 'not_found', 'No check-in for that day')),
      http.put(api(`/checkins/${DAY}`), async ({ request }) => {
        const body = (await request.json()) as Partial<Checkin>
        // The first save is slow, so a naive client sends the next one before it lands.
        await delay(firstSeen++ === 0 ? 800 : 0)
        order.push(Object.keys(body).filter((k) => body[k as keyof Checkin] != null).join('+'))
        stored = body
        return HttpResponse.json({ ...makeCheckin(), ...body, checkin_date: DAY })
      }),
    )
    const { user } = renderPage(<CheckinForm date={DAY} />)
    await screen.findByRole('group', { name: 'Mood' })
    await user.click(radio('Mood', '4'))
    await user.click(radio('Energy', '3'))
    await user.click(radio('Stress', '2'))
    await waitFor(() => expect(order).toHaveLength(3))
    expect(stored).toMatchObject({ mood: 4, energy: 3, stress: 2 })
    expect(radio('Energy', '3')).toBeChecked()
  })

  it('shows the saved check-in', async () => {
    setup(makeCheckin({ mood: 4, sleep_hours: 7.5 }))
    await loaded('Mood', '4')
    expect(screen.getByLabelText('Sleep (hours)')).toHaveValue(7.5)
  })

  it('saves a rating immediately with the whole check-in', async () => {
    const { user, puts } = setup(makeCheckin({ mood: 4 }))
    await loaded('Mood', '4')
    await user.click(radio('Energy', '5'))
    expect(radio('Energy', '5')).toBeChecked()
    await screen.findByText('Saved')
    expect(puts).toEqual([
      { mood: 4, energy: 5, stress: null, productivity: null, sleep_hours: null, note: null },
    ])
  })

  it('starts a new check-in when there is none', async () => {
    const { user, puts } = setup(null)
    await screen.findByRole('group', { name: 'Stress' })
    await user.click(radio('Stress', '2'))
    await screen.findByText('Saved')
    expect(puts[0]).toMatchObject({ stress: 2, mood: null })
  })

  it('saves sleep and note when leaving the field', async () => {
    const { user, puts } = setup(makeCheckin({ mood: 3 }))
    await loaded('Mood', '3')
    await user.type(screen.getByLabelText('Sleep (hours)'), '6.5')
    expect(puts).toHaveLength(0)
    await user.tab()
    await waitFor(() => expect(puts[0]).toMatchObject({ mood: 3, sleep_hours: 6.5 }))
    await user.type(screen.getByLabelText('Note'), 'Long day')
    await user.tab()
    await waitFor(() => expect(puts[1]).toMatchObject({ note: 'Long day', sleep_hours: 6.5 }))
  })

  it('does not save when nothing changed', async () => {
    const { user, puts } = setup(makeCheckin({ mood: 3, sleep_hours: 7 }))
    await loaded('Mood', '3')
    await user.click(screen.getByLabelText('Sleep (hours)'))
    await user.tab()
    expect(puts).toHaveLength(0)
  })

  it('rejects impossible sleep values without saving', async () => {
    const { user, puts } = setup(makeCheckin({ mood: 3 }))
    await loaded('Mood', '3')
    await user.type(screen.getByLabelText('Sleep (hours)'), '30')
    await user.tab()
    expect(await screen.findByText('Use 0 to 24 hours')).toBeInTheDocument()
    expect(puts).toHaveLength(0)
  })

  it('reverts and explains when saving fails', async () => {
    const { user } = setup(makeCheckin({ mood: 4 }))
    server.use(
      http.put(api(`/checkins/${DAY}`), () => apiError(500, 'internal_error', 'Internal server error')),
    )
    await loaded('Mood', '4')
    await user.click(radio('Mood', '1'))
    expect(await screen.findByRole('alert')).toHaveTextContent("Couldn't save")
    expect(radio('Mood', '4')).toBeChecked()
  })
})
