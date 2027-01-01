import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { RegisterPage } from '@/features/auth/RegisterPage'
import { routes } from '@/router'
import { mockSignedOut } from '@/test/server'
import { renderPage, renderRoutes } from '@/test/utils'

import { LegalLinks } from './LegalLinks'

describe('legal pages', () => {
  it.each([
    ['/privacy', 'Privacy policy'],
    ['/terms', 'Terms of service'],
    ['/legal', 'Legal notice'],
    ['/subprocessors', 'Subprocessors'],
  ])('%s is public and titled %s', async (path, title) => {
    mockSignedOut()
    renderRoutes(routes, path)
    expect(await screen.findByRole('heading', { level: 1, name: title })).toBeInTheDocument()
  })

  it('the privacy policy covers the rights it promises', async () => {
    mockSignedOut()
    renderRoutes(routes, '/privacy')
    await screen.findByRole('heading', { level: 1, name: 'Privacy policy' })
    for (const topic of [/download your data/i, /delete your account/i, /CNIL/]) {
      expect(screen.getAllByText(topic).length).toBeGreaterThan(0)
    }
  })

  it('the subprocessors page names the hosting and email providers', async () => {
    mockSignedOut()
    renderRoutes(routes, '/subprocessors')
    await screen.findByRole('heading', { level: 1, name: 'Subprocessors' })
    expect(screen.getAllByText(/OVH/).length).toBeGreaterThan(0)
    expect(screen.getAllByText(/Postmark/).length).toBeGreaterThan(0)
  })

  it('the legal menu is closed until opened, then reaches every legal page', async () => {
    const { user } = renderPage(<LegalLinks />)
    const toggle = screen.getByRole('button', { name: 'Legal' })
    expect(toggle).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('link', { name: 'Privacy' })).not.toBeInTheDocument()

    await user.click(toggle)
    expect(toggle).toHaveAttribute('aria-expanded', 'true')
    for (const name of ['Privacy', 'Terms', 'Legal notice', 'Subprocessors', 'Licences']) {
      expect(await screen.findByRole('link', { name })).toBeInTheDocument()
    }

    await user.click(toggle)
    expect(screen.queryByRole('link', { name: 'Privacy' })).not.toBeInTheDocument()
  })

  it('the legal menu starts open on a legal page, so the current one shows', () => {
    renderPage(<LegalLinks />, '/terms')
    expect(screen.getByRole('button', { name: 'Legal' })).toHaveAttribute('aria-expanded', 'true')
    expect(screen.getByRole('link', { name: 'Terms' })).toHaveAttribute('aria-current', 'page')
  })

  it('sign-up states the terms and the privacy policy', async () => {
    mockSignedOut()
    renderPage(<RegisterPage />, '/register')
    expect(screen.getByRole('link', { name: 'Terms of service' })).toHaveAttribute('href', '/terms')
    expect(screen.getByRole('link', { name: 'Privacy policy' })).toHaveAttribute('href', '/privacy')
  })
})
