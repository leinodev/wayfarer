import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'

import { FieldInputs, type FieldValues } from './FieldInputs'
import { makeFinField } from './testing'

const fields = [
  makeFinField({ label: 'Plan', type: 'select', options: ['Basic', 'Pro'] }),
  makeFinField({ label: 'Auto renew', type: 'boolean' }),
  makeFinField({ label: 'Seats', type: 'number', required: true }),
  makeFinField({ label: 'Deposit', type: 'money' }),
  makeFinField({ label: 'Contract end', type: 'date' }),
  makeFinField({ label: 'Portal', type: 'url' }),
  makeFinField({ label: 'Landlord', type: 'text' }),
]

function Harness({ onChange, errors = {} }: { onChange: (v: FieldValues) => void; errors?: Record<string, string> }) {
  const [values, setValues] = useState<FieldValues>({})
  return (
    <FieldInputs
      fields={fields}
      values={values}
      currency="USD"
      errors={errors}
      onChange={(id, v) => {
        const next = { ...values, [id]: v }
        setValues(next)
        onChange(next)
      }}
    />
  )
}

describe('FieldInputs', () => {
  it('renders nothing without fields', () => {
    const { container } = render(<FieldInputs fields={[]} values={{}} currency="EUR" errors={{}} onChange={vi.fn()} />)
    expect(container).toBeEmptyDOMElement()
  })

  it('gives each field type a fitting input and keys values by field id', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Harness onChange={onChange} />)
    const [plan, renew, seats, deposit, end, portal, landlord] = fields

    await user.selectOptions(screen.getByLabelText('Plan'), 'Pro')
    await user.click(screen.getByLabelText('Auto renew'))
    await user.type(screen.getByLabelText('Seats'), '3')
    await user.type(screen.getByLabelText('Deposit'), '12,5')
    await user.type(screen.getByLabelText('Contract end'), '2027-01-31')
    await user.type(screen.getByLabelText('Portal'), 'https://x.test')
    await user.type(screen.getByLabelText('Landlord'), 'Ann')

    expect(screen.getByLabelText('Contract end')).toHaveAttribute('type', 'date')
    expect(screen.getByLabelText('Portal')).toHaveAttribute('type', 'url')
    expect(screen.getByText('Required')).toBeInTheDocument()
    expect(screen.getByText('In USD')).toBeInTheDocument()
    expect(onChange).toHaveBeenLastCalledWith({
      [plan.id]: 'Pro',
      [renew.id]: true,
      [seats.id]: 3,
      [deposit.id]: 12.5,
      [end.id]: '2027-01-31',
      [portal.id]: 'https://x.test',
      [landlord.id]: 'Ann',
    })
  })

  it('clears a value back to null and keeps unparseable numbers as typed', async () => {
    const user = userEvent.setup()
    const onChange = vi.fn()
    render(<Harness onChange={onChange} />)
    const seats = fields[2]
    await user.type(screen.getByLabelText('Seats'), 'x')
    expect(onChange).toHaveBeenLastCalledWith({ [seats.id]: 'x' })
    await user.clear(screen.getByLabelText('Seats'))
    expect(onChange).toHaveBeenLastCalledWith({ [seats.id]: null })
    await user.selectOptions(screen.getByLabelText('Plan'), 'Pro')
    await user.selectOptions(screen.getByLabelText('Plan'), '')
    expect(onChange).toHaveBeenLastCalledWith({ [seats.id]: null, [fields[0].id]: null })
  })

  it('shows a server error on its field', () => {
    render(<FieldInputs fields={fields} values={{}} currency="EUR" errors={{ [fields[6].id]: 'Too long' }} onChange={vi.fn()} />)
    expect(screen.getByLabelText('Landlord')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.getByText('Too long')).toBeInTheDocument()
  })
})
