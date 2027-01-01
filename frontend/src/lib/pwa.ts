import { useSyncExternalStore } from 'react'

/** Chrome's install event (not in the DOM typings). */
export type InstallPromptEvent = Event & { prompt: () => Promise<unknown> }

let deferred: InstallPromptEvent | null = null
const listeners = new Set<() => void>()
const emit = () => listeners.forEach((l) => l())

/**
 * Keep Chrome's `beforeinstallprompt` so Wayfarer can offer installing at a better moment
 * than page load. Call once, early (it fires soon after the page loads). Returns a cleanup.
 */
export function listenForInstallPrompt(): () => void {
  const onPrompt = (e: Event) => {
    e.preventDefault()
    deferred = e as InstallPromptEvent
    emit()
  }
  const onInstalled = () => {
    deferred = null
    emit()
  }
  window.addEventListener('beforeinstallprompt', onPrompt)
  window.addEventListener('appinstalled', onInstalled)
  return () => {
    window.removeEventListener('beforeinstallprompt', onPrompt)
    window.removeEventListener('appinstalled', onInstalled)
    deferred = null
    emit()
  }
}

/** The kept install event, or null when the browser hasn't offered one. */
export function useInstallEvent(): InstallPromptEvent | null {
  return useSyncExternalStore(
    (l) => {
      listeners.add(l)
      return () => listeners.delete(l)
    },
    () => deferred,
    () => null,
  )
}

/** Show the browser's install dialog. The event can only be used once. */
export async function promptInstall(): Promise<void> {
  const event = deferred
  deferred = null
  emit()
  await event?.prompt()
}

/** Already running from the home screen or as an installed app. */
export function isStandalone(): boolean {
  return (
    (navigator as { standalone?: boolean }).standalone === true ||
    window.matchMedia('(display-mode: standalone)').matches
  )
}

/** iPhone and iPad Safari: installable only by hand, through Share → Add to Home Screen. */
export function isIosSafari(): boolean {
  const ua = navigator.userAgent
  return /iPhone|iPad|iPod/.test(ua) && /Safari/.test(ua) && !/CriOS|FxiOS|EdgiOS/.test(ua)
}
