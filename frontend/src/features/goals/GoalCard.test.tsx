import { screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { makeGoal } from '@/test/fixtures'
import { renderPage } from '@/test/utils'

import { GoalCard } from './GoalCard'

describe('GoalCard status', () => {
  it.each([
    ['blocked', 'Blocked'],
    ['cancelled', 'Cancelled'],
    ['failed', 'Failed'],
    ['paused', 'Paused'],
  ] as const)('shows %s with its reason', (status, label) => {
    renderPage(<GoalCard goal={makeGoal({ title: 'Trip', status, status_note: 'Waiting for the bank' })} today="2026-12-20" />)
    expect(screen.getByText(label, { selector: '[data-status]' })).toBeInTheDocument()
    expect(screen.getByText('Waiting for the bank')).toBeInTheDocument()
  })

  it('shows no badge or reason for an active goal', () => {
    renderPage(<GoalCard goal={makeGoal({ title: 'Trip' })} today="2026-12-20" />)
    expect(document.querySelector('[data-status]')).toBeNull()
  })
})
