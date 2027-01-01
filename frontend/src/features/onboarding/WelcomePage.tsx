import { Check, Compass } from 'lucide-react'
import { useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router'

import { api, errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, TextField } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { useMe } from '@/features/auth/api'
import { todayIn } from '@/lib/dates'
import { cn } from '@/lib/cn'

import { useCompleteOnboarding, useSkipOnboarding, useTemplates, type OnboardingOut } from './api'

const MAX_AREAS = 3
const AREAS = [
  { id: 'health', label: 'Health', hint: 'Sleep, fitness, energy' },
  { id: 'learning', label: 'Learning', hint: 'Languages, reading, courses' },
  { id: 'career', label: 'Career', hint: 'Projects, job search, skills' },
  { id: 'mind', label: 'Mind', hint: 'Calm, focus, less screen time' },
  { id: 'creative', label: 'Creative', hint: 'Writing, music, making things' },
] as const
type AreaId = (typeof AREAS)[number]['id']
type Step = 'areas' | 'start' | 'reminder' | 'first-log'

function Choice({
  label,
  hint,
  checked,
  disabled,
  onChange,
}: {
  label: string
  hint: string
  checked: boolean
  disabled?: boolean
  onChange: () => void
}) {
  return (
    <label
      className={cn(
        'flex min-h-11 cursor-pointer items-start gap-3 rounded-lg border p-3 text-sm has-disabled:cursor-not-allowed has-disabled:opacity-50',
        checked ? 'border-green-500/60 bg-green-900/40' : 'border-border bg-surface',
      )}
    >
      <input type="checkbox" className="mt-0.5 size-4 accent-green-500" checked={checked} disabled={disabled} onChange={onChange} />
      <span>
        <span className="font-medium">{label}</span>
        <span className="block text-fg-muted">{hint}</span>
      </span>
    </label>
  )
}

function StepShell({ title, lead, children }: { title: string; lead: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-5">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        <p className="mt-1 text-sm text-fg-muted">{lead}</p>
      </div>
      {children}
    </div>
  )
}

function FirstLog({ result, timeZone }: { result: OnboardingOut; timeZone: string }) {
  const navigate = useNavigate()
  const [logged, setLogged] = useState<string[]>([])
  const [error, setError] = useState<string | null>(null)

  async function addOne(goalId: string) {
    setError(null)
    try {
      await api(`/goals/${goalId}/entries/${todayIn(timeZone)}/increment`, { method: 'POST', json: { delta: 1 } })
      setLogged((ids) => [...ids, goalId])
    } catch (e) {
      setError(errorMessage(e))
    }
  }

  const items = result.first_log
  return (
    <StepShell
      title={items.length ? 'Log your first step' : "You're all set"}
      lead={
        items.length
          ? 'Done something today already? One tap logs it. You can always log later from Today.'
          : 'Today is where you start each day.'
      }
    >
      <FormError message={error} />
      {items.length > 0 && (
        <ul className="flex flex-col gap-2">
          {items.map((goal) => {
            const done = logged.includes(goal.id)
            return (
              <li key={goal.id} className="flex items-center gap-3 rounded-lg border border-border bg-surface p-3">
                <span className="flex-1 text-sm font-medium">{goal.title}</span>
                {done ? (
                  <Check aria-label="Logged" className="size-5 text-green-400" />
                ) : (
                  <Button size="touch" variant="secondary" aria-label={`Add 1 to ${goal.title}`} onClick={() => addOne(goal.id)}>
                    +1
                  </Button>
                )}
              </li>
            )
          })}
        </ul>
      )}
      {logged.length > 0 && (
        <p role="status" className="text-sm text-green-300">
          Logged. Nice start.
        </p>
      )}
      <div>
        <Button size="touch" onClick={() => navigate('/today', { replace: true })}>
          Go to Today
        </Button>
      </div>
    </StepShell>
  )
}

/** First run: focus areas → templates or sample data → check-in reminder → first log → Today. */
export function WelcomePage() {
  const me = useMe()
  const templates = useTemplates()
  const complete = useCompleteOnboarding()
  const skip = useSkipOnboarding()
  const navigate = useNavigate()
  const [step, setStep] = useState<Step>('areas')
  const [areas, setAreas] = useState<AreaId[]>([])
  const [chosen, setChosen] = useState<string[]>([])
  const [sample, setSample] = useState(false)
  const [time, setTime] = useState('21:00')
  const [email, setEmail] = useState(false)

  if (!me.data) return <Spinner />
  const user = me.data

  const toggle = <T,>(list: T[], item: T) => (list.includes(item) ? list.filter((x) => x !== item) : [...list, item])

  function finish() {
    complete.mutate(
      {
        areas,
        templates: chosen,
        sample_data: sample,
        checkin_time: time || null,
        email_reminder: email,
      },
      { onSuccess: () => setStep('first-log') },
    )
  }

  const offered = (templates.data ?? []).filter((t) => areas.includes(t.area))

  return (
    <div className="min-h-dvh bg-bg">
      <header className="mx-auto flex max-w-2xl items-center justify-between px-4 py-4">
        <span className="flex items-center gap-2 font-semibold">
          <Compass aria-hidden className="size-5 text-green-400" />
          Wayfarer
        </span>
        {step !== 'first-log' && (
          <Button
            variant="ghost"
            size="sm"
            loading={skip.isPending}
            onClick={() => skip.mutate(undefined, { onSuccess: () => navigate('/today', { replace: true }) })}
          >
            Skip for now
          </Button>
        )}
      </header>
      <main className="mx-auto flex max-w-2xl flex-col gap-6 px-4 pb-12">
        <FormError message={skip.isError ? errorMessage(skip.error) : null} />

        {step === 'areas' && (
          <StepShell title="What do you want to work on?" lead="Pick the areas you care about most right now.">
            <fieldset className="flex flex-col gap-2">
              <legend className="mb-2 text-sm text-fg-muted">Pick up to 3.</legend>
              {AREAS.map((area) => {
                const checked = areas.includes(area.id)
                return (
                  <Choice
                    key={area.id}
                    label={area.label}
                    hint={area.hint}
                    checked={checked}
                    disabled={!checked && areas.length >= MAX_AREAS}
                    onChange={() => setAreas((a) => toggle(a, area.id))}
                  />
                )
              })}
            </fieldset>
            <div>
              <Button size="touch" disabled={areas.length === 0} onClick={() => setStep('start')}>
                Continue
              </Button>
            </div>
          </StepShell>
        )}

        {step === 'start' && (
          <StepShell
            title="Start from a template"
            lead="Templates add a topic with goals and habits you can edit. Or start blank and add your own."
          >
            {templates.isPending ? (
              <Spinner />
            ) : (
              <fieldset className="flex flex-col gap-2">
                <legend className="sr-only">Templates</legend>
                {offered.map((t) => (
                  <Choice
                    key={t.id}
                    label={t.title}
                    hint={t.summary}
                    checked={chosen.includes(t.id)}
                    onChange={() => setChosen((c) => toggle(c, t.id))}
                  />
                ))}
              </fieldset>
            )}
            <Choice
              label="Add sample data to explore"
              hint="A made-up topic with 90 days of history, so insights and charts show up today. Remove it in one click."
              checked={sample}
              onChange={() => setSample((s) => !s)}
            />
            <div className="flex gap-3">
              <Button size="touch" variant="secondary" onClick={() => setStep('areas')}>
                Back
              </Button>
              <Button size="touch" onClick={() => setStep('reminder')}>
                Continue
              </Button>
            </div>
          </StepShell>
        )}

        {step === 'reminder' && (
          <StepShell
            title="A daily check-in"
            lead="Thirty seconds each evening: mood, energy, stress, productivity. It's what insights are built on."
          >
            <FormError message={complete.isError ? errorMessage(complete.error) : null} />
            <TextField
              type="time"
              label="Check-in time"
              hint="Leave empty for no reminder. Change it any time in Settings."
              value={time}
              onChange={(e) => setTime(e.target.value)}
            />
            <label className="flex min-h-11 items-center gap-3 text-sm has-disabled:opacity-60">
              <input
                type="checkbox"
                className="size-4 accent-green-500"
                checked={email}
                disabled={!user.email_verified}
                onChange={(e) => setEmail(e.target.checked)}
              />
              Email me a reminder
            </label>
            {!user.email_verified && (
              <p className="text-sm text-fg-muted">Confirm your email to get reminders by email.</p>
            )}
            <div className="flex gap-3">
              <Button size="touch" variant="secondary" onClick={() => setStep('start')}>
                Back
              </Button>
              <Button size="touch" loading={complete.isPending} onClick={finish}>
                Finish setup
              </Button>
            </div>
          </StepShell>
        )}

        {step === 'first-log' && complete.data && <FirstLog result={complete.data} timeZone={user.timezone} />}
      </main>
    </div>
  )
}
