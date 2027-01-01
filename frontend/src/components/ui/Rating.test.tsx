import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { Rating } from './Rating'

describe('Rating', () => {
  it('is a group of radios that reports the picked value', async () => {
    const onChange = vi.fn()
    render(<Rating label="Mood" value={null} onChange={onChange} lowLabel="Low" highLabel="Great" />)
    const group = screen.getByRole('group', { name: 'Mood' })
    expect(within(group).getAllByRole('radio')).toHaveLength(5)
    await userEvent.click(within(group).getByText('4'))
    expect(onChange).toHaveBeenCalledWith(4)
  })

  it('has 32 px chips by default and 44 px chips when large', () => {
    const { rerender } = render(<Rating label="Mood" value={2} onChange={() => {}} lowLabel="Low" highLabel="Great" />)
    expect(screen.getByText('1').className).toContain('size-8')
    rerender(<Rating label="Mood" value={2} onChange={() => {}} lowLabel="Low" highLabel="Great" size="lg" />)
    expect(screen.getByText('1').className).toContain('size-11')
    expect(screen.getByRole('radio', { name: '2' })).toBeChecked()
  })
})
