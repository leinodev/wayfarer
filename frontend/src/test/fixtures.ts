import type { Schemas } from '@/api/client'

export type Group = Schemas['GroupOut']
export type Goal = Schemas['GoalOut']
export type GoalDetail = Schemas['GoalDetailOut']
export type Step = Schemas['StepOut']

let seq = 100
export const nextId = () => `00000000-0000-4000-8000-${String(++seq).padStart(12, '0')}`

export function makeGroup(over: Partial<Group> = {}): Group {
  return {
    id: nextId(),
    name: 'Internship',
    description: null,
    color: 'green',
    icon: 'target',
    sort_order: 0,
    archived_at: null,
    created_at: '2026-10-01T10:00:00Z',
    goal_count: 0,
    avg_progress: null,
    ...over,
  }
}

export function makeGoal(over: Partial<Goal> = {}): Goal {
  return {
    id: nextId(),
    group_id: nextId(),
    title: 'Apply to internships',
    kind: 'target',
    status: 'active',
    description: null,
    why: null,
    success_criteria: null,
    priority: 3,
    effort: null,
    unit: 'applications',
    target_value: 30,
    cadence: null,
    cadence_target: null,
    min_daily_value: null,
    manual_progress: null,
    start_date: '2026-10-01',
    deadline: null,
    parent_goal_id: null,
    tags: [],
    sort_order: 0,
    completed_at: null,
    created_at: '2026-10-01T10:00:00Z',
    progress: 0,
    progress_label: '0 / 30 applications',
    expected_progress: null,
    pace_gap: null,
    steps_done: 0,
    steps_total: 0,
    last_entry_date: null,
    status_note: null,
    blocked_by_links: false,
    progress_source: 'own',
    own_progress: 0,
    subtasks_counted: 0,
    ...over,
  }
}

export function makeStep(over: Partial<Step> = {}): Step {
  return { id: nextId(), title: 'Book appointment', sort_order: 0, done_at: null, done: false, ...over }
}

export function makeGoalDetail(over: Partial<GoalDetail> = {}): GoalDetail {
  return { ...makeGoal(), steps: [], recent_entries: [], ancestors: [], children: [], links: [], artefact_count: 0, status_history: [], ...over }
}

export type GoalRef = Schemas['GoalRef']
export type Link = Schemas['LinkOut']
export type Graph = Schemas['GraphOut']
export type GraphNode = Schemas['GraphNode']

export function makeRef(over: Partial<GoalRef> = {}): GoalRef {
  return { id: nextId(), title: 'Apply to internships', group_id: nextId(), kind: 'target', status: 'active', ...over }
}

export function makeLink(over: Partial<Link> = {}): Link {
  return { id: nextId(), kind: 'supports', direction: 'outgoing', goal: makeRef(), ...over }
}

export function makeGraph(over: Partial<Graph> = {}): Graph {
  return { nodes: [], edges: [], ...over }
}

export function makeNode(over: Partial<GraphNode> = {}): GraphNode {
  return {
    id: nextId(),
    type: 'goal',
    label: 'Apply to internships',
    group_id: nextId(),
    color: 'green',
    kind: 'target',
    status: 'active',
    progress: 0,
    depth: 1,
    goal_id: null,
    ...over,
  }
}

export type Entry = Schemas['EntryOut']
export type Checkin = Schemas['CheckinOut']

export function makeEntry(over: Partial<Entry> = {}): Entry {
  return { entry_date: '2026-10-14', value: 1, note: null, ...over }
}

export function makeCheckin(over: Partial<Checkin> = {}): Checkin {
  return {
    checkin_date: '2026-10-14',
    mood: null,
    energy: null,
    stress: null,
    productivity: null,
    sleep_hours: null,
    note: null,
    ...over,
  }
}

/** Pin "now" (Date only; real timers keep user-event working). Berlin date = 2026-10-14. */
export const FIXED_NOW = new Date('2026-10-14T10:00:00Z')

export type TodayItem = Schemas['TodayItem']
export type TodayData = Schemas['TodayOut']

export function makeTodayItem(
  over: Omit<Partial<TodayItem>, 'goal'> & { goal?: Partial<Goal> } = {},
): TodayItem {
  const { goal, ...rest } = over
  const fullGoal = makeGoal(goal)
  return {
    goal: fullGoal,
    group: { id: fullGoal.group_id, name: 'Internship', color: 'green' },
    score: 1,
    state: 'on_track',
    reasons: [],
    logged_today: null,
    next_step: null,
    ...rest,
  }
}

export type InsightOut = Schemas['InsightOut']

export function makeInsight(over: Partial<InsightOut> = {}): InsightOut {
  return {
    id: `gap:${nextId()}:current`,
    kind: 'gap',
    severity: 3,
    severity_label: 'warning',
    title: '3 days without Reading',
    detail: "You haven't hit your Reading target since Oct 10.",
    goal_ids: [],
    metric: null,
    evidence: { length: 3 },
    chart: null,
    ...over,
  }
}

export type Calendar = Schemas['CalendarOut']
export type CalendarGoal = Schemas['CalendarGoalOut']

export function makeCalendarGoal(over: Partial<CalendarGoal> = {}): CalendarGoal {
  return {
    id: nextId(),
    title: 'Finish the ML course',
    group_id: 'study',
    parent_goal_id: null,
    kind: 'target',
    status: 'active',
    priority: 3,
    tags: [],
    start_date: '2026-10-01',
    deadline: '2026-12-15',
    completed_on: null,
    span_start: '2026-10-01',
    span_end: '2026-12-15',
    open_ended: false,
    overdue_days: 0,
    progress: 0.5,
    expected_progress: 0.5,
    pace_gap: 0,
    progress_label: '15 / 30 h',
    unit: 'h',
    cadence: null,
    cadence_target: null,
    ...over,
  }
}

export function makeCalendar(over: Partial<Calendar> = {}): Calendar {
  return {
    range_from: '2026-10-26',
    range_to: '2026-12-06',
    today: '2026-11-07',
    goals: [],
    activity: [],
    habit_periods: [],
    checkin_dates: [],
    artefacts_created: [],
    ...over,
  }
}

export type Artefact = Schemas['ArtefactOut']
export type ArtefactSummary = Schemas['ArtefactSummaryOut']
export type ArtefactFile = Schemas['ArtefactFileOut']

export function makeArtefact(over: Partial<Artefact> = {}): Artefact {
  return {
    id: nextId(),
    title: 'Interview notes',
    body: '',
    goal: makeRef(),
    created_at: '2026-10-14T10:00:00Z',
    updated_at: '2026-10-14T10:00:00Z',
    files: [],
    refs: [],
    backlinks: [],
    related: [],
    ...over,
  }
}

export function makeArtefactSummary(over: Partial<ArtefactSummary> = {}): ArtefactSummary {
  return {
    id: nextId(),
    title: 'Interview notes',
    goal: makeRef(),
    updated_at: '2026-10-14T10:00:00Z',
    excerpt: '',
    file_count: 0,
    ...over,
  }
}

export function makeArtefactFile(over: Partial<ArtefactFile> = {}): ArtefactFile {
  return {
    id: nextId(),
    filename: 'cv.pdf',
    content_type: 'application/pdf',
    size_bytes: 2048,
    status: 'ready',
    created_at: '2026-10-14T10:00:00Z',
    ...over,
  }
}
