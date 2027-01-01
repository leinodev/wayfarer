import { Button } from '@/components/ui/Button'
import { FormError } from '@/components/ui/Field'
import { AuthLayout } from '@/features/auth/AuthLayout'
import { INCOMPLETE_LINK } from '@/features/auth/linkProblem'
import { TextLink } from '@/features/auth/TextLink'
import { useLinkToken } from '@/features/auth/useLinkToken'

import { useUnsubscribe } from './api'

const footer = (
  <>
    Want to choose what you get instead? <TextLink to="/settings">Notification settings</TextLink>
  </>
)

/** The emailed unsubscribe link: it asks first, so link scanners can't unsubscribe anyone. */
export function UnsubscribePage() {
  const token = useLinkToken()
  const unsubscribe = useUnsubscribe()

  return (
    <AuthLayout title="Stop reminder emails" subtitle="Account emails, like password resets, still arrive." footer={footer}>
      {!token ? (
        <p className="text-sm text-fg-muted">{INCOMPLETE_LINK}</p>
      ) : unsubscribe.isSuccess ? (
        <p role="status" className="text-sm text-green-300">
          Done. You won't get reminder emails any more.
        </p>
      ) : (
        <div className="flex flex-col gap-4">
          <FormError
            message={
              unsubscribe.isError
                ? "This link doesn't work. Change reminders in your notification settings instead."
                : null
            }
          />
          <Button loading={unsubscribe.isPending} onClick={() => unsubscribe.mutate(token)}>
            Unsubscribe
          </Button>
        </div>
      )}
    </AuthLayout>
  )
}
