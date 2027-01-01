import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { ApiError } from '@/api/client'
import { makeGoal, makeGoalDetail, makeGroup } from '@/test/fixtures'

import { GoalForm, type GoalFormProps } from './GoalForm'

const internship = makeGroup({ name: 'Internship' })
const health = makeGroup({ name: 'Health' })

function setup(props: Partial<GoalFormProps> = {}) {
  const onSubmit = vi.fn()
  const user = userEvent.setup()
  render(
    <GoalForm
      groups={[internship, health]}
      defaultGroupId={internship.id}
      submitting={false}
      onSubmit={onSubmit}
      onCancel={() => {}}
      {...props}
    />,
  )
  return { user, onSubmit }
}

describe('GoalForm', () => {
  it('starts as a medium-priority target goal in the default group', () => {
    setup()
    expect(screen.getByRole('radio', { name: 'Target' })).toBeChecked()
    expect(screen.getByRole('radio', { name: 'Medium' })).toBeChecked()
    expect(screen.getByLabelText('Group')).toHaveValue(internship.id)
    expect(screen.getByLabelText('Target amount')).toBeInTheDocument()
  })

  it('shows only the fields that matter for each kind', async () => {
    const { user } = setup()
    await user.click(screen.getByRole('radio', { name: 'Habit' }))
    expect(screen.queryByLabelText('Target amount')).not.toBeInTheDocument()
    expect(screen.getByLabelText('How often')).toBeInTheDocument()
    expect(screen.queryByLabelText(/times per/i)).not.toBeInTheDocument() // daily = once a day
    await user.selectOptions(screen.getByLabelText('How often'), 'weekly')
    expect(screen.getByLabelText('Times per week')).toBeInTheDocument()

    await user.click(screen.getByRole('radio', { name: 'Milestone' }))
    expect(screen.queryByLabelText('How often')).not.toBeInTheDocument()
    expect(screen.getByLabelText('New step')).toBeInTheDocument()
  })

  it('requires an amount for target goals', async () => {
    const { user, onSubmit } = setup()
    await user.type(screen.getByLabelText('Title'), 'Apply to internships')
    await user.click(screen.getByRole('button', { name: 'Create goal' }))
    expect(await screen.findByText('Set how much you want to reach')).toBeInTheDocument()
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('submits a weekly habit', async () => {
    const { user, onSubmit } = setup({ defaultGroupId: health.id })
    await user.type(screen.getByLabelText('Title'), 'Workout')
    await user.click(screen.getByRole('radio', { name: 'Habit' }))
    await user.selectOptions(screen.getByLabelText('How often'), 'weekly')
    await user.clear(screen.getByLabelText('Times per week'))
    await user.type(screen.getByLabelText('Times per week'), '4')
    await user.type(screen.getByLabelText('Unit'), 'sessions')
    await user.click(screen.getByRole('radio', { name: 'High' }))
    await user.click(screen.getByRole('button', { name: 'Create goal' }))
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        group_id: health.id,
        title: 'Workout',
        kind: 'habit',
        cadence: 'weekly',
        cadence_target: 4,
        target_value: null,
        unit: 'sessions',
        priority: 2,
      }),
    )
  })

  it('rejects more weekly repetitions than days in a week', async () => {
    const { user, onSubmit } = setup()
    await user.type(screen.getByLabelText('Title'), 'Run')
    await user.click(screen.getByRole('radio', { name: 'Habit' }))
    await user.selectOptions(screen.getByLabelText('How often'), 'weekly')
    await user.clear(screen.getByLabelText('Times per week'))
    await user.type(screen.getByLabelText('Times per week'), '9')
    await user.click(screen.getByRole('button', { name: 'Create goal' }))
    expect(await screen.findByText('Use a whole number from 1 to 7')).toBeInTheDocument()
    expect(onSubmit).not.toHaveBeenCalled()
  })

  it('builds a milestone checklist', async () => {
    const { user, onSubmit } = setup()
    await user.type(screen.getByLabelText('Title'), 'Get my visa done')
    await user.click(screen.getByRole('radio', { name: 'Milestone' }))
    await user.type(screen.getByLabelText('New step'), 'Book appointment{Enter}')
    await user.type(screen.getByLabelText('New step'), 'Collect documents')
    await user.click(screen.getByRole('button', { name: 'Add step' }))
    await user.click(screen.getByRole('button', { name: 'Remove step Book appointment' }))
    await user.type(screen.getByLabelText('New step'), 'Attend interview{Enter}')
    await user.click(screen.getByRole('button', { name: 'Create goal' }))
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        kind: 'milestone',
        target_value: null,
        steps: ['Collect documents', 'Attend interview'],
      }),
    )
  })

  it('captures the extra details', async () => {
    const { user, onSubmit } = setup()
    await user.type(screen.getByLabelText('Title'), 'Apply')
    await user.type(screen.getByLabelText('Target amount'), '30')
    await user.click(screen.getByRole('button', { name: 'More details' }))
    await user.type(screen.getByLabelText('Why it matters'), 'Land a summer role')
    await user.type(screen.getByLabelText('Tags'), 'career, Career, applications')
    await user.selectOptions(screen.getByLabelText('Effort'), 'S')
    await user.click(screen.getByRole('button', { name: 'Create goal' }))
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        target_value: 30,
        why: 'Land a summer role',
        tags: ['career', 'applications'],
        effort: 'S',
      }),
    )
  })

  it('shows server-side field errors', () => {
    const error = new ApiError(422, 'validation_error', 'Invalid goal', [
      { loc: ['body', 'deadline'], msg: "The deadline can't be before the start date" },
    ])
    setup({ error })
    expect(screen.getByText("The deadline can't be before the start date")).toBeInTheDocument()
  })

  it('edits an existing goal without resending its checklist', async () => {
    const goal = makeGoalDetail({
      group_id: internship.id,
      title: 'Apply to internships',
      target_value: 30,
      priority: 1,
      deadline: '2026-12-01',
      why: 'Summer role',
    })
    const { user, onSubmit } = setup({ initial: goal })
    expect(screen.getByLabelText('Title')).toHaveValue('Apply to internships')
    expect(screen.getByRole('radio', { name: 'Critical' })).toBeChecked()
    await user.clear(screen.getByLabelText('Title'))
    await user.type(screen.getByLabelText('Title'), 'Apply to 30 internships')
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    const payload = onSubmit.mock.calls[0][0]
    expect(payload).toMatchObject({ title: 'Apply to 30 internships', deadline: '2026-12-01' })
    expect(payload).not.toHaveProperty('steps')
  })

  describe('parent goal', () => {
    const course = makeGoal({ group_id: internship.id, title: 'Land the internship' })
    const apply = makeGoal({ group_id: internship.id, title: 'Apply', parent_goal_id: course.id })
    const cv = makeGoal({ group_id: internship.id, title: 'Polish CV', parent_goal_id: apply.id })
    const gym = makeGoal({ group_id: health.id, title: 'Gym' })
    const goals = [course, apply, cv, gym]
    const options = () =>
      Array.from((screen.getByLabelText('Parent goal') as HTMLSelectElement).options).map((o) => o.text)

    it('offers the goals of the chosen group, indented by depth', async () => {
      const { user } = setup({ goals })
      expect(options()).toEqual(['None, directly in Internship', 'Land the internship', '— Apply', '— — Polish CV'])
      await user.selectOptions(screen.getByLabelText('Group'), health.id)
      expect(options()).toEqual(['None, directly in Health', 'Gym'])
    })

    it('starts from the default parent and submits it', async () => {
      const { user, onSubmit } = setup({ goals, defaultParent: { id: apply.id, title: apply.title } })
      expect(screen.getByLabelText('Parent goal')).toHaveValue(apply.id)
      await user.type(screen.getByLabelText('Title'), 'Write cover letter')
      await user.type(screen.getByLabelText('Target amount'), '3')
      await user.click(screen.getByRole('button', { name: 'Create goal' }))
      expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ parent_goal_id: apply.id }))
    })

    it('clears the parent when the group changes', async () => {
      const { user, onSubmit } = setup({ goals, defaultParent: { id: apply.id, title: apply.title } })
      await user.selectOptions(screen.getByLabelText('Group'), health.id)
      expect(screen.getByLabelText('Parent goal')).toHaveValue('')
      await user.type(screen.getByLabelText('Title'), 'Stretch')
      await user.type(screen.getByLabelText('Target amount'), '3')
      await user.click(screen.getByRole('button', { name: 'Create goal' }))
      expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ group_id: health.id, parent_goal_id: null }))
    })

    it('keeps a new parent the goals list has not caught up with yet', async () => {
      const fresh = { id: 'fresh-parent', title: 'Brand new goal' }
      const { user, onSubmit } = setup({ goals, defaultParent: fresh })
      expect(screen.getByLabelText('Parent goal')).toHaveValue(fresh.id)
      expect(screen.getByRole('option', { name: 'Brand new goal' })).toBeInTheDocument()
      await user.type(screen.getByLabelText('Title'), 'Write cover letter')
      await user.type(screen.getByLabelText('Target amount'), '3')
      await user.click(screen.getByRole('button', { name: 'Create goal' }))
      expect(onSubmit).toHaveBeenCalledWith(expect.objectContaining({ parent_goal_id: fresh.id }))
    })

    it("keeps an edited goal's parent even before the goals list loads it", () => {
      const parent = { id: 'p1', title: 'Hidden parent', group_id: internship.id, kind: 'target' as const, status: 'active' as const }
      setup({ goals: [], initial: makeGoalDetail({ group_id: internship.id, parent_goal_id: parent.id, ancestors: [parent] }) })
      expect(screen.getByLabelText('Parent goal')).toHaveValue('p1')
    })

    it('never offers the goal itself or its own subtasks when editing', () => {
      setup({ goals, initial: makeGoalDetail({ ...apply }) })
      expect(options()).toEqual(['None, directly in Internship', 'Land the internship'])
      expect(screen.getByLabelText('Parent goal')).toHaveValue(course.id)
    })

    it('shows a server error on the field', () => {
      const error = new ApiError(422, 'validation_error', 'Invalid goal', [
        { loc: ['body', 'parent_goal_id'], msg: 'A subtask must be in the same group as its parent' },
      ])
      setup({ goals, error })
      expect(screen.getByText('A subtask must be in the same group as its parent')).toBeInTheDocument()
    })
  })
})
