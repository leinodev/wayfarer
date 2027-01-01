import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderPage } from '@/test/utils'

import type { PlaceIn } from './api'
import { PlaceField } from './PlaceField'
import { LISBON, makePlaceHit } from './testing'

function Harness({ initial = null, onChange }: { initial?: PlaceIn | null; onChange: (p: PlaceIn | null) => void }) {
  const [value, setValue] = useState<PlaceIn | null>(initial)
  return (
    <PlaceField
      label="Place"
      value={value}
      clearable
      onChange={(p) => {
        setValue(p)
        onChange(p)
      }}
    />
  )
}

function setup(initial?: PlaceIn | null) {
  mockSignedIn()
  server.use(
    http.get(api('/travelling/places'), ({ request }) => {
      const q = new URL(request.url).searchParams.get('q') ?? ''
      const hits = [makePlaceHit(), makePlaceHit({ geoname_id: 2, name: 'Lisburn', country_code: 'GB', country_name: 'United Kingdom' })]
      return HttpResponse.json(hits.filter((h) => h.name.toLowerCase().startsWith(q.toLowerCase())))
    }),
  )
  const onChange = vi.fn()
  return { ...renderPage(<Harness initial={initial} onChange={onChange} />), onChange }
}

describe('PlaceField', () => {
  it('chooses with the keyboard', async () => {
    const { user, onChange } = setup()
    const box = screen.getByRole('combobox', { name: 'Place' })
    await user.type(box, 'lis')
    await screen.findByRole('option', { name: 'Lisburn, United Kingdom' })
    expect(box).toHaveAttribute('aria-expanded', 'true')
    await user.keyboard('{ArrowDown}{ArrowDown}{ArrowUp}{Enter}')
    expect(onChange).toHaveBeenLastCalledWith({ name: 'Lisburn', country_code: 'GB', lat: 38.71667, lon: -9.13333, geoname_id: 2 })
    expect(box).toHaveValue('Lisburn, GB')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  })

  it('closes on Escape and says when nothing matches', async () => {
    const { user } = setup()
    const box = screen.getByRole('combobox', { name: 'Place' })
    await user.type(box, 'zz')
    expect(await screen.findByText('No matching city')).toBeInTheDocument()
    await user.keyboard('{Escape}')
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument()
  })

  it('forgets a chosen place once the user types over it, and can be cleared', async () => {
    const { user, onChange } = setup(LISBON)
    const box = screen.getByRole('combobox', { name: 'Place' })
    expect(box).toHaveValue('Lisbon, PT')
    await user.type(box, 'x')
    expect(onChange).toHaveBeenLastCalledWith(null)
    await user.clear(box)
    await user.type(box, 'lis')
    await user.click(await screen.findByRole('option', { name: 'Lisbon, Portugal' }))
    await user.click(screen.getByRole('button', { name: 'Clear place' }))
    expect(onChange).toHaveBeenLastCalledWith(null)
    expect(box).toHaveValue('')
  })

  it('switches between coordinates and the list', async () => {
    const { user, onChange } = setup(LISBON)
    await user.click(screen.getByRole('button', { name: 'Enter coordinates' }))
    expect(screen.getByLabelText('Place name')).toHaveValue('Lisbon')
    expect(screen.getByLabelText('Latitude')).toHaveValue(38.71667)
    await user.clear(screen.getByLabelText('Latitude'))
    await user.type(screen.getByLabelText('Latitude'), '95')
    expect(onChange).toHaveBeenLastCalledWith(null)
    await user.click(screen.getByRole('button', { name: 'Search the list' }))
    expect(screen.getByRole('combobox', { name: 'Place' })).toHaveValue('')
    expect(onChange).toHaveBeenLastCalledWith(null)
  })
})
