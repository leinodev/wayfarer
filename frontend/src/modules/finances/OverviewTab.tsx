import { AlertTriangle, Network } from 'lucide-react'
import { useId } from 'react'
import { useSearchParams } from 'react-router'

import { EmptyState } from '@/components/ui/EmptyState'
import { SegmentedControl } from '@/components/ui/SegmentedControl'
import { Spinner } from '@/components/ui/Spinner'
import { formatDate } from '@/lib/format'

import { useFinanceGraph, type FinGraph, type GraphWindow } from './api'
import { FinanceFlow } from './FinanceFlow'
import { FinanceNetwork } from './FinanceNetwork'
import { fundedTotals, isItem } from './graphModel'
import { formatMoney } from './money'

const WINDOWS: { value: GraphWindow; label: string }[] = [
  { value: 'regular', label: 'Regular' },
  { value: 'year', label: 'Year' },
  { value: '6m', label: '6M' },
  { value: '3m', label: '3M' },
  { value: '1m', label: '1M' },
  { value: '2w', label: '2W' },
  { value: 'week', label: 'Week' },
  { value: 'today', label: 'Today' },
]
const VIEWS = [
  { value: 'network', label: 'Network' },
  { value: 'flow', label: 'Flow' },
] as const
type View = (typeof VIEWS)[number]['value']

export function OverviewTab() {
  const [params, setParams] = useSearchParams()
  const rawWindow = params.get('window')
  const window = WINDOWS.some((w) => w.value === rawWindow) ? (rawWindow as GraphWindow) : 'regular'
  const view: View = params.get('view') === 'flow' ? 'flow' : 'network'
  const graph = useFinanceGraph(window)
  const set = (key: string, value: string) =>
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        next.set(key, value)
        return next
      },
      { replace: true },
    )

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap gap-x-6 gap-y-2">
        <SegmentedControl name="finance-window" legend="Window" options={WINDOWS} value={window} onChange={(v) => set('window', v)} />
        <SegmentedControl name="finance-view" legend="View" options={[...VIEWS]} value={view} onChange={(v) => set('view', v)} />
      </div>
      {graph.isPending ? (
        <Spinner />
      ) : graph.isError ? (
        <EmptyState icon={Network} title="Couldn't load the overview" description="Please try again in a moment." />
      ) : (
        <Overview graph={graph.data} view={view} />
      )}
    </div>
  )
}

function Overview({ graph, view }: { graph: FinGraph; view: View }) {
  const base = graph.base_currency
  const warnings = graph.warnings.length
  return (
    <>
      <Totals graph={graph} />
      {graph.range && (
        <p className="text-xs text-fg-muted">
          {formatDate(graph.range.from)} – {formatDate(graph.range.to)}
        </p>
      )}
      {warnings > 0 && (
        <p role="status" className="flex items-center gap-2 rounded-lg border border-amber-500/40 px-3 py-2 text-sm text-amber-200">
          <AlertTriangle aria-hidden className="size-4" />
          {warnings === 1
            ? '1 item has no exchange rate yet and is left out.'
            : `${warnings} items have no exchange rate yet and are left out.`}
        </p>
      )}
      {graph.nodes.length === 0 ? (
        <EmptyState icon={Network} title="Nothing in this window" description="No income or expense falls in this period." />
      ) : (
        <>
          {view === 'network' ? <FinanceNetwork graph={graph} /> : <FinanceFlow graph={graph} />}
          <ItemsTable graph={graph} base={base} />
        </>
      )}
    </>
  )
}

function Totals({ graph }: { graph: FinGraph }) {
  const id = useId()
  const t = graph.totals
  const base = graph.base_currency
  const net = `${t.net >= 0 ? '+' : '−'}${formatMoney(Math.abs(t.net), base)}`
  const cells: [string, string, string?][] = [
    ['In', formatMoney(t.income, base), 'text-green-300'],
    ['Out', formatMoney(t.expense, base), 'text-red-300'],
    ['Net', net],
    ['Unallocated', formatMoney(t.unallocated, base)],
    ['Unfunded', formatMoney(t.unfunded, base), t.unfunded > 0 ? 'text-amber-300' : undefined],
  ]
  return (
    <section aria-labelledby={id} className="rounded-[10px] border border-border bg-surface px-4 py-3">
      <h2 id={id} className="sr-only">
        Totals
      </h2>
      <dl className="flex flex-wrap gap-x-8 gap-y-2">
        {cells.map(([label, value, tone]) => (
          <div key={label}>
            <dt className="text-xs text-fg-muted">{label}</dt>
            <dd className={`text-lg font-semibold tabular ${tone ?? ''}`}>{value}</dd>
          </div>
        ))}
      </dl>
    </section>
  )
}

function ItemsTable({ graph, base }: { graph: FinGraph; base: string }) {
  const { into, out } = fundedTotals(graph)
  const items = graph.nodes.filter(isItem)
  return (
    <div className="overflow-x-auto rounded-[10px] border border-border">
      <table aria-label="Items in this window" className="w-full text-sm">
        <thead className="bg-surface text-left text-xs text-fg-faint">
          <tr>
            <th className="px-3 py-2 font-medium">Item</th>
            <th className="px-3 py-2 font-medium">Kind</th>
            <th className="px-3 py-2 text-right font-medium">Amount ({base})</th>
            <th className="px-3 py-2 text-right font-medium">Connected</th>
          </tr>
        </thead>
        <tbody>
          {items.map((n) => (
            <tr key={n.id} className="border-t border-border">
              <td className="px-3 py-2">{n.label}</td>
              <td className="px-3 py-2 text-fg-muted">{n.type === 'income' ? 'Income' : 'Expense'}</td>
              <td className="px-3 py-2 text-right tabular">{formatMoney(n.value, base)}</td>
              <td className="px-3 py-2 text-right tabular text-fg-muted">
                {formatMoney((n.type === 'income' ? out.get(n.id) : into.get(n.id)) ?? 0, base)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
