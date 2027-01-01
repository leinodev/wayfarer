import { zodResolver } from '@hookform/resolvers/zod'
import { ChevronDown, Plus, X } from 'lucide-react'
import { useEffect, useState, type KeyboardEvent } from 'react'
import { Controller, useForm, useWatch } from 'react-hook-form'
import { z } from 'zod'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { controlClass, FormError, SelectField, TextareaField, TextField } from '@/components/ui/Field'
import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { cn } from '@/lib/cn'
import type { Group } from '@/features/groups/api'
import { ModuleSlots } from '@/modules/ModuleSlots'
import type { SlotProps } from '@/modules/types'

import type { Goal, GoalDetail, GoalIn } from './api'
import { CADENCES, EFFORTS, KINDS, MAX_DAYS_PER_PERIOD, PRIORITIES } from './goalMeta'
import { buildForest, descendantIds, flattenForest } from './hierarchy'

const schema = z
  .object({
    title: z
      .string()
      .trim()
      .min(1, { error: 'Give your goal a title' })
      .max(120, { error: 'Keep it under 120 characters' }),
    group_id: z.string().min(1, { error: 'Choose a group' }),
    parent_goal_id: z.string(),
    kind: z.enum(['milestone', 'target', 'habit']),
    priority: z.enum(['1', '2', '3', '4']),
    target_value: z.string(),
    unit: z.string().max(32, { error: 'Keep the unit short' }),
    cadence: z.enum(['daily', 'weekly', 'monthly']),
    cadence_target: z.string(),
    min_daily_value: z.string(),
    manual_progress: z.string(),
    deadline: z.string(),
    start_date: z.string(),
    why: z.string(),
    success_criteria: z.string(),
    description: z.string(),
    effort: z.enum(['', 'S', 'M', 'L']),
    tags: z.string(),
  })
  .superRefine((v, ctx) => {
    const issue = (path: string, message: string) =>
      ctx.addIssue({ code: 'custom', path: [path], message })
    if (v.kind === 'target' && !(Number(v.target_value) > 0)) {
      issue('target_value', 'Set how much you want to reach')
    }
    if (v.kind === 'habit' && v.cadence !== 'daily') {
      const n = Number(v.cadence_target)
      const max = MAX_DAYS_PER_PERIOD[v.cadence]
      if (!Number.isInteger(n) || n < 1 || n > max) {
        issue('cadence_target', `Use a whole number from 1 to ${max}`)
      }
    }
    if (v.kind === 'habit' && v.min_daily_value !== '' && !(Number(v.min_daily_value) >= 0)) {
      issue('min_daily_value', 'Use zero or a positive number')
    }
    if (v.manual_progress !== '') {
      const p = Number(v.manual_progress)
      if (!Number.isInteger(p) || p < 0 || p > 100) issue('manual_progress', 'Use 0 to 100')
    }
    if (v.deadline && v.start_date && v.deadline < v.start_date) {
      issue('deadline', "The deadline can't be before the start date")
    }
  })

type FormValues = z.infer<typeof schema>
export type GoalPayload = GoalIn

const DETAIL_FIELDS = ['why', 'success_criteria', 'description', 'effort', 'tags', 'start_date']

const str = (v: number | string | null | undefined) => (v == null ? '' : String(v))

function defaultsFrom(initial: GoalDetail | undefined, groupId: string, parentId: string): FormValues {
  return {
    title: initial?.title ?? '',
    group_id: initial?.group_id ?? groupId,
    parent_goal_id: initial ? (initial.parent_goal_id ?? '') : parentId,
    kind: initial?.kind ?? 'target',
    priority: str(initial?.priority ?? 3) as FormValues['priority'],
    target_value: str(initial?.target_value),
    unit: initial?.unit ?? '',
    cadence: initial?.cadence ?? 'daily',
    cadence_target: str(initial?.cadence_target ?? 3),
    min_daily_value: str(initial?.min_daily_value),
    manual_progress: str(initial?.manual_progress),
    deadline: initial?.deadline ?? '',
    start_date: initial?.start_date ?? '',
    why: initial?.why ?? '',
    success_criteria: initial?.success_criteria ?? '',
    description: initial?.description ?? '',
    effort: initial?.effort ?? '',
    tags: initial?.tags.join(', ') ?? '',
  }
}

function parseTags(raw: string): string[] {
  return [...new Set(raw.split(',').map((t) => t.trim().toLowerCase()).filter(Boolean))]
}

function toPayload(v: FormValues, steps: string[] | null): GoalPayload {
  const text = (s: string) => s.trim() || null
  const habit = v.kind === 'habit'
  const payload: GoalPayload = {
    group_id: v.group_id,
    parent_goal_id: v.parent_goal_id || null,
    title: v.title.trim(),
    kind: v.kind,
    priority: Number(v.priority),
    description: text(v.description),
    why: text(v.why),
    success_criteria: text(v.success_criteria),
    effort: v.effort || null,
    unit: text(v.unit),
    target_value: v.kind === 'target' ? Number(v.target_value) : null,
    cadence: habit ? v.cadence : null,
    cadence_target: habit ? (v.cadence === 'daily' ? 1 : Number(v.cadence_target)) : null,
    min_daily_value: habit && v.min_daily_value !== '' ? Number(v.min_daily_value) : null,
    manual_progress: v.kind === 'milestone' && v.manual_progress !== '' ? Number(v.manual_progress) : null,
    deadline: v.deadline || null,
    start_date: v.start_date || null,
    tags: parseTags(v.tags),
  }
  if (steps !== null) payload.steps = v.kind === 'milestone' ? steps : []
  return payload
}

export type GoalFormProps = {
  groups: Group[]
  /** Every goal, for choosing a parent. */
  goals?: Goal[]
  defaultGroupId?: string
  /** Preselected parent ("Add subtask"); named here because the goals list may be stale. */
  defaultParent?: { id: string; title: string }
  initial?: GoalDetail
  submitting: boolean
  error?: unknown
  onSubmit: (payload: GoalPayload) => void
  onCancel: () => void
  /** Lets enabled modules add a section; their savers run after the goal is saved. */
  registerSave?: SlotProps['GoalFormSection']['registerSave']
}

export function GoalForm({
  groups,
  goals = [],
  defaultGroupId,
  defaultParent,
  initial,
  submitting,
  error,
  onSubmit,
  onCancel,
  registerSave,
}: GoalFormProps) {
  const editing = initial !== undefined
  const {
    register,
    control,
    handleSubmit,
    setValue,
    setError,
    formState: { errors },
  } = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: defaultsFrom(initial, defaultGroupId ?? groups[0]?.id ?? '', defaultParent?.id ?? ''),
  })
  const [steps, setSteps] = useState<string[]>([])
  const [newStep, setNewStep] = useState('')
  const kind = useWatch({ control, name: 'kind' })
  const cadence = useWatch({ control, name: 'cadence' })
  const period = CADENCES.find((c) => c.value === cadence)?.period ?? 'week'

  // A subtask lives in its parent's group; a goal can't sit under itself or its own subtasks.
  const groupId = useWatch({ control, name: 'group_id' })
  const parentId = useWatch({ control, name: 'parent_goal_id' })
  const groupName = groups.find((g) => g.id === groupId)?.name ?? 'the group'
  const excluded = initial ? descendantIds(goals, initial.id) : new Set<string>()
  const parentOptions = flattenForest(buildForest(goals.filter((g) => g.group_id === groupId))).filter(
    ({ goal }) => !excluded.has(goal.id),
  )
  // A just-created parent may be missing from a cached goals list: keep it selectable by name.
  const knownParent = defaultParent ?? initial?.ancestors.at(-1)
  const missingParent =
    parentId && knownParent?.id === parentId && !parentOptions.some(({ goal }) => goal.id === parentId)
      ? knownParent
      : null

  const serverFieldErrors = fieldErrors(error)
  useEffect(() => {
    for (const [field, message] of Object.entries(fieldErrors(error))) {
      if (field in schema.shape) setError(field as keyof FormValues, { message })
    }
  }, [error, setError])

  // "More details" opens by itself when it has content or a server error to show,
  // until the user toggles it explicitly.
  const [moreToggled, setMoreToggled] = useState<boolean | null>(null)
  const showMore =
    moreToggled ??
    (Boolean(initial?.why || initial?.success_criteria || initial?.description || initial?.tags.length) ||
      Object.keys(serverFieldErrors).some((f) => DETAIL_FIELDS.includes(f)))
  const setShowMore = (update: (open: boolean) => boolean) => setMoreToggled(update(showMore))
  const generalError =
    error && Object.keys(serverFieldErrors).length === 0 ? errorMessage(error) : null

  const addStep = () => {
    const title = newStep.trim()
    if (!title) return
    setSteps((s) => [...s, title])
    setNewStep('')
  }
  const onStepKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      addStep()
    }
  }

  const submit = handleSubmit((values) => onSubmit(toPayload(values, editing ? null : steps)))

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-5">
      <FormError message={generalError} />
      <TextField
        label="Title"
        placeholder="e.g. Get my visa done"
        error={errors.title?.message}
        {...register('title')}
      />

      <Controller
        control={control}
        name="kind"
        render={({ field }) => (
          <SegmentedControl
            name="kind"
            legend="Kind"
            value={field.value}
            onChange={field.onChange}
            className="grid grid-cols-3"
            itemClassName="justify-center"
            options={KINDS.map((k) => ({ value: k.value, label: k.label }))}
          />
        )}
      />
      <p className="-mt-3 text-xs text-fg-muted">{KINDS.find((k) => k.value === kind)?.hint}</p>

      {kind === 'target' && (
        <div className="grid grid-cols-2 gap-3">
          <TextField
            label="Target amount"
            type="number"
            inputMode="decimal"
            step="any"
            min={0}
            error={errors.target_value?.message}
            {...register('target_value')}
          />
          <TextField label="Unit" placeholder="applications" error={errors.unit?.message} {...register('unit')} />
        </div>
      )}

      {kind === 'habit' && (
        <div className="grid grid-cols-2 gap-3">
          <SelectField label="How often" {...register('cadence')}>
            {CADENCES.map((c) => (
              <option key={c.value} value={c.value}>
                {c.label}
              </option>
            ))}
          </SelectField>
          {cadence !== 'daily' ? (
            <TextField
              label={`Times per ${period}`}
              type="number"
              inputMode="numeric"
              min={1}
              max={MAX_DAYS_PER_PERIOD[cadence]}
              error={errors.cadence_target?.message}
              {...register('cadence_target')}
            />
          ) : (
            <div />
          )}
          <TextField label="Unit" placeholder="minutes" error={errors.unit?.message} {...register('unit')} />
          <TextField
            label="Minimum per day"
            type="number"
            inputMode="decimal"
            step="any"
            min={0}
            hint="Optional. A day counts only at this amount."
            error={errors.min_daily_value?.message}
            {...register('min_daily_value')}
          />
        </div>
      )}

      {kind === 'milestone' && !editing && (
        <div className="flex flex-col gap-2">
          <span className="text-sm font-medium">Checklist</span>
          {steps.length > 0 && (
            <ol className="flex flex-col gap-1">
              {steps.map((s, i) => (
                <li
                  key={`${s}-${i}`}
                  className="flex items-center justify-between gap-2 rounded-lg bg-surface-2 px-3 py-1.5 text-sm"
                >
                  <span>
                    <span className="mr-2 text-fg-faint tabular">{i + 1}.</span>
                    {s}
                  </span>
                  <button
                    type="button"
                    aria-label={`Remove step ${s}`}
                    onClick={() => setSteps((all) => all.filter((_, j) => j !== i))}
                    className="rounded p-1 text-fg-muted hover:text-red-300"
                  >
                    <X aria-hidden className="size-3.5" />
                  </button>
                </li>
              ))}
            </ol>
          )}
          <div className="flex gap-2">
            <input
              aria-label="New step"
              placeholder="Add a step and press Enter"
              value={newStep}
              onChange={(e) => setNewStep(e.target.value)}
              onKeyDown={onStepKey}
              className={controlClass}
            />
            <Button variant="secondary" onClick={addStep}>
              <Plus aria-hidden className="size-4" />
              Add step
            </Button>
          </div>
        </div>
      )}

      {kind === 'milestone' && editing && initial.steps_total === 0 && (
        <TextField
          label="Progress (%)"
          type="number"
          min={0}
          max={100}
          hint="No checklist yet, so progress is set by hand."
          error={errors.manual_progress?.message}
          {...register('manual_progress')}
        />
      )}

      <Controller
        control={control}
        name="priority"
        render={({ field }) => (
          <SegmentedControl
            name="priority"
            legend="Priority"
            value={field.value}
            onChange={field.onChange}
            className="grid grid-cols-4"
            itemClassName="justify-center"
            options={PRIORITIES.map((p) => ({ value: String(p.value) as FormValues['priority'], label: p.label }))}
          />
        )}
      />

      <div className="grid grid-cols-2 gap-3">
        <SelectField
          label="Group"
          error={errors.group_id?.message}
          // A subtask lives in its parent's group, so a new group means no parent.
          {...register('group_id', { onChange: () => setValue('parent_goal_id', '') })}
        >
          {groups.map((g) => (
            <option key={g.id} value={g.id}>
              {g.name}
            </option>
          ))}
        </SelectField>
        <TextField label="Deadline" type="date" error={errors.deadline?.message} {...register('deadline')} />
      </div>

      <SelectField
        label="Parent goal"
        hint="Optional. Makes this a subtask of another goal."
        error={errors.parent_goal_id?.message}
        {...register('parent_goal_id')}
      >
        <option value="">None, directly in {groupName}</option>
        {missingParent && <option value={missingParent.id}>{missingParent.title}</option>}
        {parentOptions.map(({ goal, depth }) => (
          <option key={goal.id} value={goal.id}>
            {'— '.repeat(depth)}
            {goal.title}
          </option>
        ))}
      </SelectField>

      {registerSave && <ModuleSlots slot="GoalFormSection" goalId={initial?.id} registerSave={registerSave} />}

      <div className="flex flex-col gap-4">
        <button
          type="button"
          aria-expanded={showMore}
          onClick={() => setShowMore((s) => !s)}
          className="flex items-center gap-1.5 self-start text-sm font-medium text-fg-muted hover:text-fg"
        >
          <ChevronDown aria-hidden className={cn('size-4 transition-transform', showMore && 'rotate-180')} />
          More details
        </button>
        {showMore && (
          <div className="flex flex-col gap-4">
            <TextareaField
              label="Why it matters"
              hint="Shown when Wayfarer nudges you. Make it personal."
              error={errors.why?.message}
              {...register('why')}
            />
            <TextareaField
              label="What does done look like?"
              error={errors.success_criteria?.message}
              {...register('success_criteria')}
            />
            <TextareaField label="Notes" error={errors.description?.message} {...register('description')} />
            <div className="grid grid-cols-2 gap-3">
              <SelectField label="Effort" error={errors.effort?.message} {...register('effort')}>
                <option value="">Not set</option>
                {EFFORTS.map((e) => (
                  <option key={e.value} value={e.value}>
                    {e.label}
                  </option>
                ))}
              </SelectField>
              <TextField
                label="Start date"
                type="date"
                hint="Defaults to today."
                error={errors.start_date?.message}
                {...register('start_date')}
              />
            </div>
            <TextField
              label="Tags"
              placeholder="career, paperwork"
              hint="Comma-separated. Used to compare goals across groups."
              error={errors.tags?.message}
              {...register('tags')}
            />
          </div>
        )}
      </div>

      <div className="flex justify-end gap-2 border-t border-border pt-4">
        <Button variant="ghost" onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" loading={submitting}>
          {editing ? 'Save changes' : 'Create goal'}
        </Button>
      </div>
    </form>
  )
}
