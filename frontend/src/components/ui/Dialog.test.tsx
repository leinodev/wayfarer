import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { Dialog } from './Dialog'

function Page({ onClose }: { onClose: () => void }) {
  const [ticks, setTicks] = useState(0)
  return (
    <>
      <button type="button" onClick={() => setTicks((t) => t + 1)}>
        Refresh {ticks}
      </button>
      {/* An inline onClose, as pages write it: a new function on every render. */}
      <Dialog open onClose={() => onClose()} title="New trip">
        <label>
          Title <input />
        </label>
        <label>
          Departure <input />
        </label>
      </Dialog>
    </>
  )
}

describe('Dialog', () => {
  it('starts on the first field', () => {
    render(<Page onClose={() => {}} />)
    expect(screen.getByLabelText('Title')).toHaveFocus()
  })

  it('keeps focus where the user is when the page behind it re-renders', async () => {
    const user = userEvent.setup()
    render(<Page onClose={() => {}} />)
    await user.click(screen.getByLabelText('Departure'))
    screen.getByRole('button', { name: /Refresh/, hidden: true }).click()
    await screen.findByText('Refresh 1', { exact: false, selector: 'button' }).catch(() => {})
    expect(screen.getByLabelText('Departure')).toHaveFocus()
  })

  it('still closes on Escape with the latest onClose', async () => {
    const user = userEvent.setup()
    const onClose = vi.fn()
    render(<Page onClose={onClose} />)
    screen.getByRole('button', { name: /Refresh/, hidden: true }).click()
    await user.keyboard('{Escape}')
    expect(onClose).toHaveBeenCalledTimes(1)
  })
})
