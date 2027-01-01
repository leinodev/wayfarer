import { screen, within } from '@testing-library/react'
import { http, HttpResponse } from 'msw'
import { describe, expect, it, vi } from 'vitest'

import { api, mockSignedIn, server } from '@/test/server'
import { renderRoutes } from '@/test/utils'

import type { FinGraph } from './api'
import { formatMoney } from './money'
import { OverviewTab } from './OverviewTab'

const graph: FinGraph = {
  window: 'regular',
  range: null,
  base_currency: 'EUR',
  nodes: [
    { id: 'salary', type: 'income', label: 'Salary', value: 3000, frequency: 'monthly', goal_missing: null, over_allocated: false },
    { id: 'rent', type: 'expense', label: 'Rent', value: 900, frequency: 'monthly', goal_missing: null, over_allocated: false },
    { id: 'category:home', type: 'category', label: 'Housing', value: 900, frequency: null, goal_missing: null, over_allocated: false, color: 'sky' },
    { id: 'category:fixed', type: 'category', label: 'Fixed costs', value: 900, frequency: null, goal_missing: null, over_allocated: false, color: 'rose' },
    { id: 'goal:g1', type: 'goal', label: 'Own a flat', value: 900, frequency: null, goal_missing: false, over_allocated: false },
  ],
  edges: [
    { source: 'salary', target: 'rent', type: 'funds', value: 900 },
    { source: 'rent', target: 'category:home', type: 'categorized', value: null },
    { source: 'rent', target: 'category:fixed', type: 'categorized', value: null },
    { source: 'rent', target: 'goal:g1', type: 'caused_by', value: null },
  ],
  totals: { income: 3000, expense: 900, net: 2100, unallocated: 2100, unfunded: 0, over_committed: [] },
  warnings: [],
}

function setup(path = '/finances', data: FinGraph = graph) {
  mockSignedIn()
  const requests: string[] = []
  server.use(
    http.get(api('/finances/graph'), ({ request }) => {
      requests.push(new URL(request.url).search)
      return HttpResponse.json(data)
    }),
  )
  return { ...renderRoutes([{ path: '/finances', element: <OverviewTab /> }], path), requests }
}

describe('OverviewTab', () => {
  it('shows totals in the base currency', async () => {
    setup()
    const totals = await screen.findByRole('region', { name: 'Totals' })
    expect(within(totals).getByText(formatMoney(3000, 'EUR'))).toBeInTheDocument()
    expect(within(totals).getByText(`+${formatMoney(2100, 'EUR')}`)).toBeInTheDocument()
  })

  it('changes the window in the request and the URL', async () => {
    const { user, requests, router } = setup()
    await screen.findByRole('region', { name: 'Totals' })
    expect(requests).toContain('?window=regular')
    await user.click(screen.getByRole('radio', { name: '6M' }))
    await vi.waitFor(() => expect(requests).toContain('?window=6m'))
    expect(router.state.location.search).toContain('window=6m')
  })

  it('draws items and goals as named links', async () => {
    setup()
    const network = await screen.findByRole('group', { name: 'Money network' })
    const links = within(network).getAllByRole('link')
    expect(links.map((l) => l.getAttribute('aria-label')?.split(',')[0])).toEqual(['Salary', 'Rent', 'Own a flat'])
    expect(within(network).getByRole('link', { name: `Rent, expense, ${formatMoney(900, 'EUR')}` })).toHaveAttribute(
      'href',
      '/finances?tab=items&item=rent',
    )
    expect(within(network).getByRole('link', { name: /^Own a flat, goal/ })).toHaveAttribute('href', '/goals/g1')
  })

  it('draws each category as an area around its items, not as a node', async () => {
    setup()
    const network = await screen.findByRole('group', { name: 'Money network' })
    const housing = within(network).getByRole('group', { name: 'Housing category: Rent' })
    const fixed = within(network).getByRole('group', { name: 'Fixed costs category: Rent' })
    for (const area of [housing, fixed]) {
      expect(area.querySelector('circle')).toHaveAttribute('fill-opacity')
      expect(within(area).getByText(area === housing ? 'Housing' : 'Fixed costs')).toBeInTheDocument()
    }
    // No line ties an item to its category: membership is the area.
    expect(network.querySelectorAll('line')).toHaveLength(2)
  })

  it('shows the flow with an unallocated sink', async () => {
    setup('/finances?view=flow')
    const flow = await screen.findByRole('group', { name: 'Money flow' })
    expect(within(flow).getByText('Unallocated')).toBeInTheDocument()
    expect(within(flow).getByText('Salary')).toBeInTheDocument()
  })

  it('lists items in a table as well', async () => {
    setup()
    const table = await screen.findByRole('table', { name: 'Items in this window' })
    expect(within(table).getByRole('row', { name: /Salary/ })).toHaveTextContent(formatMoney(3000, 'EUR'))
    expect(within(table).queryByRole('row', { name: /Housing/ })).not.toBeInTheDocument()
  })

  it('warns about items without an exchange rate', async () => {
    setup('/finances', { ...graph, warnings: [{ item_id: 'x', code: 'no_rate' }] })
    expect(await screen.findByText('1 item has no exchange rate yet and is left out.')).toBeInTheDocument()
  })

  it('says when a window is empty', async () => {
    setup('/finances?window=today', { ...graph, nodes: [], edges: [] })
    expect(await screen.findByText('Nothing in this window')).toBeInTheDocument()
  })
})

describe('OverviewTab assets', () => {
  const withAssets: FinGraph = {
    ...graph,
    nodes: [
      ...graph.nodes,
      { id: 'asset:flat', type: 'asset', label: 'Flat', value: 3000, frequency: null, goal_missing: null, over_allocated: false },
    ],
    edges: [...graph.edges, { source: 'asset:flat', target: 'salary', type: 'generates', value: null }],
  }

  it('draws an asset as a node that links to it, tied to the items it generates', async () => {
    setup('/finances', withAssets)
    const network = await screen.findByRole('group', { name: 'Money network' })
    expect(within(network).getByRole('link', { name: `Flat, asset, ${formatMoney(3000, 'EUR')}` })).toHaveAttribute(
      'href',
      '/finances?tab=assets&asset=flat',
    )
    expect(network.querySelectorAll('line')).toHaveLength(3)
  })

  it('keeps assets out of the items table and the totals', async () => {
    setup('/finances', withAssets)
    const table = await screen.findByRole('table', { name: 'Items in this window' })
    expect(within(table).queryByRole('row', { name: /Flat/ })).not.toBeInTheDocument()
    const totals = screen.getByRole('region', { name: 'Totals' })
    expect(within(totals).getByText(formatMoney(3000, 'EUR'))).toBeInTheDocument()
  })
})
