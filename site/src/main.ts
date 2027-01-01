import { startGlobe } from './globe'

const canvas = document.querySelector<HTMLCanvasElement>('[data-globe]')
if (canvas) {
  const accent = getComputedStyle(document.documentElement).getPropertyValue('--green-400').trim() || '#5adba0'
  const stop = startGlobe(canvas, accent)
  // Without WebGL the static compass stays; with it, the canvas takes over.
  document.documentElement.classList.toggle('has-globe', stop !== null)
}

document.querySelector('[data-year]')?.replaceChildren(String(new Date().getFullYear()))
