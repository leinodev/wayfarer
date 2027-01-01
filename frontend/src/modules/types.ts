import type { LucideIcon } from 'lucide-react'
import type { ComponentType } from 'react'

/** Something a module draws on the core calendar (core knows nothing else about it). */
export type CalendarExtra = {
  id: string
  date: string
  label: string
  detail?: string
  tone: 'income' | 'expense' | 'neutral'
  status?: 'paid' | 'skipped' | 'due' | 'overdue' | 'upcoming'
  href?: string
}

/** Saves a module's part of an entity once its host has saved the entity itself. */
export type EntitySaver = (entityId: string) => Promise<void>
/** Saves a module's part of a goal once core has saved the goal itself. */
export type GoalSaver = EntitySaver

/** Props core passes to each slot. */
export type SlotProps = {
  TodayPanel: object
  GoalPanel: { goalId: string }
  /**
   * Extra fields inside the goal create/edit form (so no submit buttons: use type="button").
   * `goalId` is set when editing. Register a saver; core runs it after the goal is saved and
   * never waits on a failure, so the module reports its own errors.
   */
  GoalFormSection: { goalId?: string; registerSave: (save: GoalSaver) => () => void }
  /**
   * Fields a module adds to a form of another module's entity, named by `kind` (e.g.
   * 'travelling.trip'). Render nothing for kinds you don't handle. `entityId` is set when editing;
   * the registered saver runs after the host saved the entity, as in GoalFormSection.
   */
  EntityFormSection: { kind: string; entityId?: string; registerSave: (save: EntitySaver) => () => void }
  /** A compact read-only part of another module's entity view (e.g. a trip row), by `kind`. */
  EntityPanel: { kind: string; entityId: string }
}
export type SlotName = keyof SlotProps

/** What a module's lazily loaded manifest provides. Everything but the page is optional. */
export type ModuleManifest = {
  Page: ComponentType
  calendarLayer?: { label: string; fetch: (from: string, to: string) => Promise<CalendarExtra[]> }
} & { [S in SlotName]?: ComponentType<SlotProps[S]> }

/** Static nav metadata; the rest of the module is only fetched once it is enabled and used. */
export type ModuleEntry = {
  label: string
  path: string
  icon: LucideIcon
  load: () => Promise<{ default: ModuleManifest }>
}

/** One module's calendar entries for the visible range, under the label its layer gave. */
export type ExtraLayer = { id: string; label: string; extras: CalendarExtra[] }
