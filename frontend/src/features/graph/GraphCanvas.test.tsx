import { act, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { makeGraph, makeNode } from '@/test/fixtures'

import { GraphCanvas } from './GraphCanvas'

const study = makeNode({ id: 'study', group_id: 'study', type: 'group', label: 'Study', depth: 0, kind: null, status: null, progress: null })
const course = makeNode({ id: 'course', label: 'Course', group_id: 'study' })
const portfolio = makeNode({ id: 'portfolio', label: 'Portfolio', group_id: 'study', depth: 2, status: 'completed' })
const loner = makeNode({ id: 'loner', label: 'Loner', group_id: 'study' })
const graph = makeGraph({
  nodes: [study, course, portfolio, loner],
  edges: [
    { id: 'c1', source: 'study', target: 'course', type: 'contains', directed: false, via: null },
    { id: 's1', source: 'course', target: 'portfolio', type: 'subtask', directed: true, via: null },
    { id: 'l1', source: 'portfolio', target: 'loner', type: 'related', directed: false, via: null },
  ],
})

function setup(props: Partial<Parameters<typeof GraphCanvas>[0]> = {}) {
  const onOpen = vi.fn()
  const user = userEvent.setup()
  render(
    <>
      <h2 id="title">Graph</h2>
      <GraphCanvas graph={graph} labelledBy="title" onOpen={onOpen} {...props} />
    </>,
  )
  const node = (name: RegExp) => screen.getByRole('link', { name })
  return { user, onOpen, node }
}

describe('GraphCanvas', () => {
  it('opens a node on click', () => {
    const { onOpen, node } = setup()
    // A bare click: user-event's synthetic mousedown has no `view`, which d3-drag needs.
    fireEvent.click(node(/^Goal: Course/))
    expect(onOpen).toHaveBeenCalledWith(expect.objectContaining({ id: 'course' }))
  })

  it('dims everything not connected to the hovered node', async () => {
    const { user, node } = setup()
    await user.hover(node(/^Goal: Course/))
    expect(node(/^Goal: Portfolio/)).toHaveAttribute('opacity', '1')
    expect(node(/^Group: Study/)).toHaveAttribute('opacity', '1')
    expect(node(/^Goal: Loner/)).toHaveAttribute('opacity', '0.2')
    await user.unhover(node(/^Goal: Course/))
    expect(node(/^Goal: Loner/)).toHaveAttribute('opacity', '1')
  })

  it('names closed goals and draws them faded', () => {
    const { node } = setup()
    const portfolioNode = node(/^Goal: Portfolio, Study, 2 connections, 0% done, completed$/)
    expect(portfolioNode.querySelector('circle')).toHaveAttribute('fill-opacity', '0.35')
  })

  it('labels every node briefly when compact', () => {
    const long = makeNode({ id: 'long', label: 'Read the internship handbook twice', group_id: 'study' })
    setup({ compact: true, graph: makeGraph({ nodes: [study, long], edges: [] }) })
    const labels = [...document.querySelectorAll('svg text')].map((t) => t.textContent)
    expect(labels).toEqual(['Study', 'Read the internship h…'])
  })

  it('treats a drag as a move, not a click', () => {
    const { onOpen, node } = setup()
    const course = node(/^Goal: Course/)
    // d3-drag follows the pointer on the event's view. jsdom's MouseEvent constructor rejects
    // vitest's window, so the view is attached afterwards.
    const mouse = (type: string, x: number) => {
      const event = new MouseEvent(type, { bubbles: true, cancelable: true, clientX: x, clientY: x })
      Object.defineProperty(event, 'view', { value: window })
      return event
    }
    act(() => {
      course.dispatchEvent(mouse('mousedown', 10))
      window.dispatchEvent(mouse('mousemove', 80))
      window.dispatchEvent(mouse('mouseup', 80))
    })
    fireEvent.click(course)
    expect(onOpen).not.toHaveBeenCalled()
  })

  it('keeps the view and node positions when the data refreshes', () => {
    const onOpen = vi.fn()
    const view = (data: typeof graph) => (
      <>
        <h2 id="title">Graph</h2>
        <GraphCanvas graph={data} labelledBy="title" onOpen={onOpen} />
      </>
    )
    const { rerender } = render(view(graph))
    const canvas = () => document.querySelector('svg > g')?.getAttribute('transform')
    const at = (name: RegExp) => {
      const [x, y] = (screen.getByRole('link', { name }).getAttribute('transform') ?? '')
        .match(/-?[\d.]+/g)!
        .map(Number)
      return { x, y }
    }
    const before = { canvas: canvas(), course: at(/^Goal: Course/) }

    const extra = makeNode({ id: 'extra', label: 'Extra', group_id: 'study' })
    rerender(view(makeGraph({ nodes: [...graph.nodes, extra], edges: graph.edges })))

    expect(canvas()).toBe(before.canvas)
    const after = at(/^Goal: Course/)
    expect(Math.hypot(after.x - before.course.x, after.y - before.course.y)).toBeLessThan(40)
  })

  it('draws artefacts as squares named after their goal, and names the shadow edges', () => {
    const note = makeNode({ id: 'note', type: 'artefact', label: 'Retro', group_id: 'study', goal_id: 'course', depth: 0, kind: null, status: null, progress: null })
    const brief = makeNode({ id: 'brief', type: 'artefact', label: 'Brief', group_id: 'study', goal_id: 'loner', depth: 0, kind: null, status: null, progress: null })
    const shadow = makeGraph({
      nodes: [...graph.nodes, note, brief],
      edges: [
        ...graph.edges,
        { id: 'a1', source: 'course', target: 'note', type: 'attached', directed: false, via: null },
        { id: 'd1', source: 'note', target: 'brief', type: 'derived', directed: true, via: 'supports' },
        { id: 'w1', source: 'brief', target: 'note', type: 'wikilink', directed: true, via: null },
      ],
    })
    setup({ graph: shadow })
    const artefact = screen.getByRole('link', { name: /^Artefact: Retro, on Course, 2 connections$/ })
    expect(artefact.querySelector('rect')).not.toBeNull()
    expect(artefact.querySelector('circle')).toBeNull()
    expect(screen.getByRole('link', { name: /^Goal: Course/ }).querySelector('circle')).not.toBeNull()
    expect(screen.getByText('has artefact')).toBeInTheDocument()
    expect(screen.getByText('related via supports')).toBeInTheDocument()
    expect(screen.getByText('links to')).toBeInTheDocument()
  })
})

