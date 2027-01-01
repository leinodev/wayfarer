import { useSearchParams } from 'react-router'

import { SegmentedControl } from '@/components/ui/SegmentedControl'

import { AssetsTab } from './AssetsTab'
import { CategoriesTab } from './CategoriesTab'
import { ItemsTab } from './ItemsTab'
import { OverviewTab } from './OverviewTab'
import { SettingsTab } from './SettingsTab'

const TABS = [
  { value: 'overview', label: 'Overview' },
  { value: 'items', label: 'Items' },
  { value: 'assets', label: 'Assets' },
  { value: 'categories', label: 'Categories' },
  { value: 'settings', label: 'Settings' },
] as const
type Tab = (typeof TABS)[number]['value']

export function FinancesPage() {
  const [params, setParams] = useSearchParams()
  const raw = params.get('tab')
  const tab: Tab = TABS.some((t) => t.value === raw) ? (raw as Tab) : 'overview'
  const setTab = (next: Tab) =>
    setParams((prev) => {
      const out = new URLSearchParams(prev)
      out.set('tab', next)
      out.delete('item')
      out.delete('asset')
      return out
    })
  const openAsset = (id: string | null) =>
    setParams((prev) => {
      const out = new URLSearchParams(prev)
      if (id) out.set('asset', id)
      else out.delete('asset')
      return out
    })
  const openItem = (id: string | null) =>
    setParams((prev) => {
      const out = new URLSearchParams(prev)
      if (id) out.set('item', id)
      else out.delete('item')
      return out
    })

  return (
    <section className="flex flex-col gap-5">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight">Finances</h1>
        <p className="mt-1 text-sm text-fg-muted">What comes in, what goes out, what pays for what, and what you own.</p>
      </header>
      <SegmentedControl name="finances-tab" legend="Section" hideLegend options={[...TABS]} value={tab} onChange={setTab} />
      {tab === 'overview' && <OverviewTab />}
      {tab === 'items' && <ItemsTab openItemId={params.get('item')} onOpenItem={openItem} />}
      {tab === 'assets' && <AssetsTab openAssetId={params.get('asset')} onOpenAsset={openAsset} />}
      {tab === 'categories' && <CategoriesTab />}
      {tab === 'settings' && <SettingsTab />}
    </section>
  )
}
