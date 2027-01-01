import { screen } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it } from 'vitest'

import { routes } from '@/router'
import { api, mockSignedOut, server } from '@/test/server'
import { renderPage, renderRoutes } from '@/test/utils'

import { LicencesPage } from './LicencesPage'

describe('LicencesPage', () => {
  it('states the AGPL licence and links to its full text', async () => {
    renderPage(<LicencesPage />, '/licences')
    expect(await screen.findByRole('heading', { level: 1, name: 'Licences' })).toBeInTheDocument()
    expect(screen.getByText(/GNU Affero General Public License/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /full licence text/i })).toHaveAttribute(
      'href',
      'https://www.gnu.org/licenses/agpl-3.0.html',
    )
  })

  it('credits GeoNames for the city data', async () => {
    renderPage(<LicencesPage />, '/licences')
    expect(await screen.findByText(/GeoNames/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'CC BY 4.0' })).toHaveAttribute(
      'href',
      'https://creativecommons.org/licenses/by/4.0/',
    )
  })

  it('links to the source of the running version when there is one', async () => {
    server.use(
      http.get(api('/meta'), () =>
        HttpResponse.json({ version: 'abc123', source_url: 'https://code.example.test/tree/abc123' }),
      ),
    )
    renderPage(<LicencesPage />, '/licences')
    expect(await screen.findByRole('link', { name: /source code of this version/i })).toHaveAttribute(
      'href',
      'https://code.example.test/tree/abc123',
    )
  })

  it('is reachable without signing in', async () => {
    mockSignedOut()
    renderRoutes(routes, '/licences')
    expect(await screen.findByRole('heading', { level: 1, name: 'Licences' })).toBeInTheDocument()
  })
})
