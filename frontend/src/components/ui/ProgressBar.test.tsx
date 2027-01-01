import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { ProgressBar } from './ProgressBar'

describe('ProgressBar', () => {
  it('exposes progress to assistive technology', () => {
    render(<ProgressBar value={0.4} label="Visa progress" />)
    const bar = screen.getByRole('progressbar', { name: 'Visa progress' })
    expect(bar).toHaveAttribute('aria-valuenow', '40')
    expect(bar).toHaveAttribute('aria-valuemin', '0')
    expect(bar).toHaveAttribute('aria-valuemax', '100')
  })

  it('clamps out-of-range values', () => {
    render(<ProgressBar value={1.7} label="x" />)
    expect(screen.getByRole('progressbar')).toHaveAttribute('aria-valuenow', '100')
  })

  it('marks the expected pace and flags falling behind', () => {
    render(<ProgressBar value={0.2} expected={0.5} label="Applications" />)
    const bar = screen.getByRole('progressbar')
    expect(bar).toHaveAttribute('aria-valuetext', '20% · expected 50% by now')
    expect(bar).toHaveAttribute('data-tone', 'behind')
  })

  it('says nothing about pace before any progress is expected', () => {
    const { container } = render(<ProgressBar value={0} expected={0} label="Visa" />)
    expect(screen.getByRole('progressbar')).not.toHaveAttribute('aria-valuetext')
    expect(container.querySelector('[title^="Expected"]')).toBeNull()
  })

  it('can be purely decorative inside an already-labelled control', () => {
    render(<ProgressBar value={0.5} label="x" decorative />)
    expect(screen.queryByRole('progressbar')).not.toBeInTheDocument()
  })

  it('is on track when at or ahead of pace', () => {
    render(<ProgressBar value={0.6} expected={0.5} label="Applications" />)
    expect(screen.getByRole('progressbar')).toHaveAttribute('data-tone', 'on-track')
  })
})
