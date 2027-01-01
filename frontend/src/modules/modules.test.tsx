import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { AppShell } from '@/components/layout/AppShell'
import { GoalDialog } from '@/features/goals/GoalDialog'
import { makeGoal, makeGoalDetail, makeGroup } from '@/test/fixtures'
import { api, apiError, mockSignedIn, server } from '@/test/server'
import { Landing, renderPage, renderRoutes } from '@/test/utils'

import { ModuleRoute } from './ModuleRoute'
import { ModuleSlots } from './ModuleSlots'
import { useModuleEnabled } from './useModules'

const saved = vi.hoisted(() => ({ ids: [] as string[], fail: false }))

vi.mock('./registry', async () => {
  const { Puzzle } = await import('lucide-react')
  const { useEffect } = await import('react')
  function FakeGoalSection({
    goalId,
    registerSave,
  }: {
    goalId?: string
    registerSave: (save: (id: string) => Promise<void>) => () => void
  }) {
    useEffect(
      () =>
        registerSave(async (id) => {
          if (saved.fail) throw new Error('module save failed')
          saved.ids.push(id)
        }),
      [registerSave],
    )
    return <p>fake extra for {goalId ?? 'a new goal'}</p>
  }
  return {
    MODULE_REGISTRY: {
      fake: {
        label: 'Fake',
        path: '/fake',
        icon: Puzzle,
        load: async () => ({
          default: {
            Page: () => <p>fake page</p>,
            TodayPanel: () => {
              throw new Error('boom')
            },
            GoalPanel: ({ goalId }: { goalId: string }) => <p>money for {goalId}</p>,
            GoalFormSection: FakeGoalSection,
            EntityPanel: ({ kind, entityId }: { kind: string; entityId: string }) =>
              kind === 'fake.thing' ? <p>panel for {entityId}</p> : null,
          },
        }),
      },
    },
  }
})

function EnabledProbe() {
  return <p>{useModuleEnabled('fake') ? 'fake is on' : 'fake is off'}</p>
}

const CORE_NAV = ['Today', 'Goals', 'Calendar', 'Graph', 'Artefacts', 'Check-in', 'Insights', 'Dashboard']

const routes = [
  {
    element: <AppShell />,
    children: [
      {
        path: '/today',
        element: (
          <>
            <ModuleSlots slot="TodayPanel" />
            <p>goals list</p>
          </>
        ),
      },
      { path: '/goal', element: <ModuleSlots slot="GoalPanel" goalId="g1" /> },
      { path: '/fake', element: <ModuleRoute id="fake" /> },
      {
        path: '/entity',
        element: (
          <>
            <ModuleSlots slot="EntityPanel" kind="fake.thing" entityId="e1" />
            <ModuleSlots slot="EntityPanel" kind="other.thing" entityId="e2" />
            <EnabledProbe />
          </>
        ),
      },
      { path: '/', element: <Landing name="home" /> },
    ],
  },
]

function mockModules(body: { id: string; label: string }[]) {
  server.use(http.get(api('/modules'), () => HttpResponse.json(body)))
}

function mainNav() {
  return screen.getAllByRole('navigation', { name: /main/i })[0]
}

describe('pluggable modules', () => {
  it('shows only core navigation when no module is enabled', async () => {
    mockSignedIn()
    mockModules([])
    renderRoutes(routes, '/today')
    expect(await screen.findByText('goals list')).toBeInTheDocument()
    const links = within(mainNav()).getAllByRole('link').map((l) => l.textContent)
    expect(links).toEqual(CORE_NAV)
  })

  it('redirects a disabled module route home', async () => {
    mockSignedIn()
    mockModules([])
    renderRoutes(routes, '/fake')
    expect(await screen.findByText('landed on home')).toBeInTheDocument()
  })

  it('adds an enabled module to the navigation and renders its page', async () => {
    mockSignedIn()
    mockModules([{ id: 'fake', label: 'Fake' }])
    renderRoutes(routes, '/fake')
    expect(await screen.findByText('fake page')).toBeInTheDocument()
    expect(await within(mainNav()).findByRole('link', { name: 'Fake' })).toHaveAttribute('href', '/fake')
  })

  it('ignores ids the frontend does not know', async () => {
    mockSignedIn()
    mockModules([{ id: 'unknown', label: 'Unknown' }])
    renderRoutes(routes, '/today')
    await screen.findByText('goals list')
    expect(within(mainNav()).getAllByRole('link')).toHaveLength(CORE_NAV.length)
  })

  it('swallows a crashing slot and keeps the page', async () => {
    mockSignedIn()
    mockModules([{ id: 'fake', label: 'Fake' }])
    const error = vi.spyOn(console, 'error').mockImplementation(() => {})
    renderRoutes(routes, '/today')
    await within(mainNav()).findByRole('link', { name: 'Fake' })
    expect(screen.getByText('goals list')).toBeInTheDocument()
    await vi.waitFor(() => expect(error).toHaveBeenCalled())
    expect(screen.getByText('goals list')).toBeInTheDocument()
    error.mockRestore()
  })

  it('passes props to slots', async () => {
    mockSignedIn()
    mockModules([{ id: 'fake', label: 'Fake' }])
    renderRoutes(routes, '/goal')
    expect(await screen.findByText('money for g1')).toBeInTheDocument()
  })

  it('treats a failing module list as no modules', async () => {
    mockSignedIn()
    server.use(http.get(api('/modules'), () => apiError(500, 'internal_error', 'boom')))
    renderRoutes(routes, '/fake')
    expect(await screen.findByText('landed on home')).toBeInTheDocument()
    expect(within(mainNav()).getAllByRole('link')).toHaveLength(CORE_NAV.length)
  })
})

describe('entity slots', () => {
  it("renders a module's panel only for the entity kinds it handles", async () => {
    mockSignedIn()
    mockModules([{ id: 'fake', label: 'Fake' }])
    renderRoutes(routes, '/entity')
    expect(await screen.findByText('panel for e1')).toBeInTheDocument()
    expect(screen.queryByText('panel for e2')).not.toBeInTheDocument()
    expect(screen.getByText('fake is on')).toBeInTheDocument()
  })

  it('tells a module whether another one is enabled', async () => {
    mockSignedIn()
    mockModules([])
    renderRoutes(routes, '/entity')
    expect(await screen.findByText('fake is off')).toBeInTheDocument()
  })
})

describe('module sections in the goal dialog', () => {
  const group = makeGroup({ name: 'Internship' })

  function setup(modules: { id: string; label: string }[], goal?: ReturnType<typeof makeGoalDetail>) {
    mockSignedIn()
    mockModules(modules)
    saved.ids = []
    saved.fail = false
    const created = makeGoal({ group_id: group.id, title: 'Apply' })
    const calls: string[] = []
    server.use(
      http.get(api('/groups'), () => HttpResponse.json([group])),
      http.get(api('/goals'), () => HttpResponse.json([])),
      http.post(api('/goals'), () => {
        calls.push('POST /goals')
        return HttpResponse.json(makeGoalDetail(created), { status: 201 })
      }),
      http.patch(api('/goals/:id'), ({ params }) => {
        calls.push(`PATCH /goals/${String(params.id)}`)
        return HttpResponse.json(goal)
      }),
    )
    const onClose = vi.fn()
    const onCreated = vi.fn()
    const view = renderPage(<GoalDialog open goal={goal} onClose={onClose} onCreated={onCreated} />)
    return { ...view, created, calls, onClose, onCreated }
  }

  async function createGoal(user: ReturnType<typeof setup>['user']) {
    const dialog = await screen.findByRole('dialog', { name: 'New goal' })
    await user.type(await within(dialog).findByLabelText('Title'), 'Apply')
    await user.type(within(dialog).getByLabelText('Target amount'), '30')
    await user.click(within(dialog).getByRole('button', { name: 'Create goal' }))
  }

  it("renders each module's section and saves it with the new goal's id", async () => {
    const { user, created, calls, onClose, onCreated } = setup([{ id: 'fake', label: 'Fake' }])
    expect(await screen.findByText('fake extra for a new goal')).toBeInTheDocument()
    await createGoal(user)
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(calls).toEqual(['POST /goals'])
    expect(saved.ids).toEqual([created.id])
    expect(onCreated).toHaveBeenCalledWith(expect.objectContaining({ id: created.id }))
  })

  it('still closes when a module fails to save', async () => {
    const { user, onClose } = setup([{ id: 'fake', label: 'Fake' }])
    saved.fail = true
    await screen.findByText('fake extra for a new goal')
    await createGoal(user)
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(saved.ids).toEqual([])
  })

  it('passes the goal id when editing and saves after the update', async () => {
    const goal = makeGoalDetail({ group_id: group.id, title: 'Existing' })
    const { user, calls, onClose } = setup([{ id: 'fake', label: 'Fake' }], goal)
    expect(await screen.findByText(`fake extra for ${goal.id}`)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: 'Save changes' }))
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(calls).toEqual([`PATCH /goals/${goal.id}`])
    expect(saved.ids).toEqual([goal.id])
  })

  it('is exactly the core dialog with no module enabled', async () => {
    const { user, calls, onClose } = setup([])
    await createGoal(user)
    await vi.waitFor(() => expect(onClose).toHaveBeenCalled())
    expect(screen.queryByText(/fake extra/)).not.toBeInTheDocument()
    expect(calls).toEqual(['POST /goals'])
    expect(saved.ids).toEqual([])
  })
})
