import type { PlaceIn } from './api'

/** One stop being edited; `key` keeps React rows stable while stops are reordered. */
export type StopDraft = { key: string; place: PlaceIn | null; arrive_on: string; depart_on: string }

let keys = 0
export const newStop = (place: PlaceIn | null = null): StopDraft => ({ key: `stop-${++keys}`, place, arrive_on: '', depart_on: '' })
