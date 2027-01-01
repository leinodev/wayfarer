import { act, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { useMe } from '@/features/auth/api'
import { listenForInstallPrompt } from '@/lib/pwa'
import { FIXED_NOW } from '@/test/fixtures'
import { mockSignedIn, testUser } from '@/test/server'
import { renderPage } from '@/test/utils'

import { InstallPrompt } from './InstallPrompt'

const IPHONE =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 18_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.0 Mobile/15E148 Safari/604.1'

/** What Chrome fires when the app can be installed. */
function fireInstallable() {
  const prompt = vi.fn().mockResolvedValue(undefined)
  const event = Object.assign(new Event('beforeinstallprompt', { cancelable: true }), {
    prompt,
    userChoice: Promise.resolve({ outcome: 'accepted' }),
  })
  act(() => window.dispatchEvent(event))
  return { prompt, event }
}

/** Shows the signed-in name once /users/me has loaded, so "nothing shown" is meaningful. */
function Loaded() {
  const me = useMe()
  return <p>{me.data?.display_name}</p>
}

async function setup(createdAt = '2026-10-01T09:00:00Z') {
  mockSignedIn({ ...testUser, created_at: createdAt })
  const view = renderPage(
    <>
      <Loaded />
      <InstallPrompt />
    </>,
  )
  await screen.findByText('Ada')
  return view
}

describe('InstallPrompt', () => {
  let stop: () => void
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(FIXED_NOW)
    stop = listenForInstallPrompt()
  })
  afterEach(() => {
    stop()
    vi.useRealTimers()
    vi.restoreAllMocks()
    delete (navigator as { standalone?: boolean }).standalone
  })

  it('offers installing once the account is three days old', async () => {
    const { event, prompt } = fireInstallable()
    expect(event.defaultPrevented).toBe(true)
    const { user } = await setup()
    await user.click(await screen.findByRole('button', { name: 'Install' }))
    expect(prompt).toHaveBeenCalled()
    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
  })

  it('waits until day three', async () => {
    fireInstallable()
    await setup('2026-10-12T09:00:00Z')
    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
  })

  it('stays away when the browser cannot install it', async () => {
    await setup()
    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
    expect(screen.queryByText(/home screen/i)).not.toBeInTheDocument()
  })

  it('explains Add to Home Screen on iPhone, which has no install event', async () => {
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(IPHONE)
    await setup()
    expect(await screen.findByText(/tap share, then add to home screen/i)).toBeInTheDocument()
  })

  it('stays away when already installed', async () => {
    vi.spyOn(navigator, 'userAgent', 'get').mockReturnValue(IPHONE)
    ;(navigator as { standalone?: boolean }).standalone = true
    await setup()
    expect(screen.queryByText(/home screen/i)).not.toBeInTheDocument()
  })

  it('remembers "Not now"', async () => {
    fireInstallable()
    const { user, unmount } = await setup()
    await user.click(await screen.findByRole('button', { name: 'Not now' }))
    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
    unmount()
    await setup()
    expect(screen.queryByRole('button', { name: 'Install' })).not.toBeInTheDocument()
  })
})
