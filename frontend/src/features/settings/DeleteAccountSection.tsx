import { useQueryClient } from '@tanstack/react-query'
import { useState, type FormEvent } from 'react'
import { useNavigate } from 'react-router'

import { errorMessage, fieldErrors } from '@/api/client'
import { Button } from '@/components/ui/Button'
import { Dialog } from '@/components/ui/Dialog'
import { FormError, TextField } from '@/components/ui/Field'
import { useCancelDeletion, useRequestDeletion, type User } from '@/features/auth/api'
import { formatDay } from '@/lib/dates'

import { Notice, SettingsSection } from './SettingsSection'

function DeleteDialog({ user, onClose }: { user: User; onClose: () => void }) {
  const request = useRequestDeletion()
  const qc = useQueryClient()
  const navigate = useNavigate()
  const [password, setPassword] = useState('')
  const passwordError = fieldErrors(request.error).password

  const onSubmit = (e: FormEvent) => {
    e.preventDefault()
    request.mutate(user.has_password ? { password } : {}, {
      onSuccess: (result) => {
        if (result.status !== 'scheduled') return
        // The server ended every session, this one included.
        qc.clear()
        navigate('/login?deletion=scheduled', { replace: true })
      },
    })
  }

  return (
    <Dialog
      open
      onClose={onClose}
      title="Delete your account?"
      description="Your goals, check-ins, artefacts, files and module data will be deleted for good."
    >
      {request.data?.status === 'confirm_sent' ? (
        <Notice>Check your inbox: we sent you a link to confirm. It works for 1 hour.</Notice>
      ) : (
        <form noValidate onSubmit={onSubmit} className="flex flex-col gap-4">
          <p className="text-sm text-fg-muted">
            You'll be signed out everywhere. You have 7 days to change your mind: sign in again or
            use the link we email you. After that, nothing can be recovered. Download your data
            first if you want a copy.
          </p>
          <FormError message={request.isError && !passwordError ? errorMessage(request.error) : null} />
          {user.has_password && (
            <TextField
              label="Password"
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              error={passwordError}
            />
          )}
          <div className="flex flex-wrap justify-end gap-3">
            <Button type="button" variant="secondary" onClick={onClose}>
              Keep my account
            </Button>
            <Button type="submit" variant="danger" loading={request.isPending}>
              {user.has_password ? 'Delete my account' : 'Email me a link'}
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  )
}

export function DeleteAccountSection({ user }: { user: User }) {
  const [open, setOpen] = useState(false)
  const cancel = useCancelDeletion()
  const scheduled = user.deletion_scheduled_for

  return (
    <SettingsSection
      title="Delete account"
      description="Delete your account and everything in it, after a 7-day grace period."
    >
      <FormError message={cancel.isError ? errorMessage(cancel.error) : null} />
      {cancel.isSuccess ? (
        <Notice>Your account will not be deleted.</Notice>
      ) : scheduled ? (
        <div className="flex flex-col gap-3">
          <p className="text-sm text-amber-300">Your account will be deleted on {formatDay(scheduled)}.</p>
          <div>
            <Button variant="secondary" loading={cancel.isPending} onClick={() => cancel.mutate()}>
              Cancel deletion
            </Button>
          </div>
        </div>
      ) : (
        <div>
          <Button variant="danger" onClick={() => setOpen(true)}>
            Delete my account
          </Button>
        </div>
      )}
      {open && <DeleteDialog user={user} onClose={() => setOpen(false)} />}
    </SettingsSection>
  )
}
