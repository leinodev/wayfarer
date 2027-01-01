import { useState, type FormEvent } from 'react'

import { api, errorMessage } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { FormError, SelectField, TextField } from '@/components/ui/Field'
import { Spinner } from '@/components/ui/Spinner'
import { useMe, type User } from '@/features/auth/api'
import { useMeta } from '@/features/legal/useMeta'
import {
  useNotificationPrefs,
  useSaveNotificationPrefs,
  useSendTestNotification,
  type NotificationPrefs,
} from '@/features/notifications/api'
import { PushBlockedError, pushSupport, subscribeThisDevice } from '@/lib/push'

import { Notice, SettingsSection } from './SettingsSection'

const DAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const BLOCKED =
  'Notifications are blocked for this site. Allow them in your browser’s site settings, then try again.'

function Checkbox({
  label,
  checked,
  disabled,
  onChange,
}: {
  label: string
  checked: boolean
  disabled?: boolean
  onChange: (value: boolean) => void
}) {
  return (
    <label className="flex min-h-11 items-center gap-3 text-sm has-disabled:opacity-60">
      <input
        type="checkbox"
        className="size-4 accent-green-500"
        checked={checked}
        disabled={disabled}
        onChange={(e) => onChange(e.target.checked)}
      />
      {label}
    </label>
  )
}

function testResult(push: number, email: boolean): string {
  const devices = push === 1 ? '1 device' : `${push} devices`
  if (push && email) return `Sent to ${devices} and your email.`
  if (push) return `Sent to ${devices}.`
  if (email) return 'Sent to your email.'
  return 'Nothing to send to yet: confirm your email or allow notifications on a device.'
}

function PushChoice({
  checked,
  onChange,
}: {
  checked: boolean
  onChange: (value: boolean) => void
}) {
  const meta = useMeta()
  const support = pushSupport()
  const hint = 'text-sm text-fg-muted'
  if (meta.isPending) return null
  if (!meta.data?.push_public_key) return <p className={hint}>Push notifications aren't set up on this server.</p>
  if (support === 'needs-install') {
    return (
      <p className={hint}>
        On iPhone and iPad, add Wayfarer to your Home Screen (Share, then Add to Home Screen) and open it from
        there to get push notifications.
      </p>
    )
  }
  if (support === 'unsupported') return <p className={hint}>This browser can't show notifications.</p>
  return <Checkbox label="Push notifications on this device" checked={checked} onChange={onChange} />
}

function NotificationsForm({ prefs, user }: { prefs: NotificationPrefs; user: User }) {
  const save = useSaveNotificationPrefs()
  const test = useSendTestNotification()
  const meta = useMeta()
  const [email, setEmail] = useState(prefs.email)
  const [push, setPush] = useState(prefs.push)
  const [times, setTimes] = useState<Record<string, string>>(prefs.times)
  const [weeklyDay, setWeeklyDay] = useState(prefs.weekly_day)
  const [quietStart, setQuietStart] = useState(prefs.quiet_start ?? '')
  const [quietEnd, setQuietEnd] = useState(prefs.quiet_end ?? '')
  const [problem, setProblem] = useState<string | null>(null)
  const [subscribing, setSubscribing] = useState(false)

  async function submit(event: FormEvent) {
    event.preventDefault()
    setProblem(null)
    const key = meta.data?.push_public_key
    if (push && key && pushSupport() === 'supported') {
      setSubscribing(true)
      try {
        const subscription = await subscribeThisDevice(key)
        await api('/notifications/push-subscriptions', { method: 'POST', json: subscription })
      } catch (error) {
        setProblem(error instanceof PushBlockedError ? BLOCKED : errorMessage(error))
        return
      } finally {
        setSubscribing(false)
      }
    }
    save.mutate({
      email,
      push,
      times: Object.fromEntries(Object.entries(times).filter(([, at]) => at)),
      weekly_day: weeklyDay,
      quiet_start: quietStart || null,
      quiet_end: quietEnd || null,
    })
  }

  return (
    <form noValidate onSubmit={submit} className="flex flex-col gap-4">
      <FormError message={problem ?? (save.isError ? errorMessage(save.error) : null)} />
      <fieldset className="flex flex-col gap-1">
        <legend className="mb-1 text-sm font-medium">Send reminders by</legend>
        <Checkbox label="Email" checked={email} disabled={!user.email_verified} onChange={setEmail} />
        {!user.email_verified && (
          <p className="text-sm text-fg-muted">Confirm your email to get reminders by email.</p>
        )}
        <PushChoice checked={push} onChange={setPush} />
      </fieldset>

      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="mb-1 text-sm font-medium">When (your local time; leave empty to turn off)</legend>
        {prefs.kinds.map(({ kind, label }) => (
          <TextField
            key={kind}
            type="time"
            label={label}
            value={times[kind] ?? ''}
            onChange={(e) => setTimes((t) => ({ ...t, [kind]: e.target.value }))}
          />
        ))}
        <SelectField label="Weekly review day" value={weeklyDay} onChange={(e) => setWeeklyDay(Number(e.target.value))}>
          {DAYS.map((day, i) => (
            <option key={day} value={i}>
              {day}
            </option>
          ))}
        </SelectField>
      </fieldset>

      <fieldset className="grid gap-3 sm:grid-cols-2">
        <legend className="mb-1 text-sm font-medium">Quiet hours (nothing is sent)</legend>
        <TextField type="time" label="Quiet from" value={quietStart} onChange={(e) => setQuietStart(e.target.value)} />
        <TextField type="time" label="Quiet until" value={quietEnd} onChange={(e) => setQuietEnd(e.target.value)} />
      </fieldset>

      <div className="flex flex-wrap items-center gap-3">
        <Button type="submit" loading={subscribing || save.isPending}>
          Save notification settings
        </Button>
        <Button type="button" variant="secondary" loading={test.isPending} onClick={() => test.mutate()}>
          Send a test notification
        </Button>
        {save.isSuccess && <Notice>Saved</Notice>}
        {test.isSuccess && <Notice>{testResult(test.data.push, test.data.email)}</Notice>}
      </div>
      <FormError message={test.isError ? errorMessage(test.error) : null} />
    </form>
  )
}

export function NotificationsSection() {
  const prefs = useNotificationPrefs()
  const me = useMe().data
  return (
    <div id="notifications" className="scroll-mt-20">
      <SettingsSection
        title="Notifications"
        description="Reminders for your check-in, habits due today and a weekly review. Everything is off until you turn it on."
      >
        {prefs.data && me ? (
          <NotificationsForm prefs={prefs.data} user={me} />
        ) : prefs.isError ? (
          <FormError message={errorMessage(prefs.error)} />
        ) : (
          <Spinner />
        )}
      </SettingsSection>
    </div>
  )
}
