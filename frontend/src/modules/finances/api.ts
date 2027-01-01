import { useMutation, useQuery, useQueryClient, type QueryClient } from '@tanstack/react-query'

import { api, type Schemas } from '@/api/client'

export type FinItem = Schemas['FinItemOut']
export type FinItemIn = Schemas['FinItemIn']
export type FinCategory = Schemas['FinCategoryOut']
export type FinCategoryIn = Schemas['FinCategoryIn']
export type FinField = Schemas['FinFieldOut']
export type FinFieldIn = Schemas['FinFieldIn']
export type FinGraph = Schemas['FinanceGraphOut']
export type FinReminder = Schemas['FinReminderOut']
export type FinCalendarEntry = Schemas['FinCalendarEntryOut']
export type ItemKind = Schemas['ItemKind']
export type Frequency = Schemas['Frequency']
export type FieldType = Schemas['FieldType']
export type FinAsset = Schemas['FinAssetOut']
export type FinAssetIn = Schemas['FinAssetIn']
export type FinAssetType = Schemas['FinAssetTypeOut']
export type FinValuation = Schemas['FinValuationOut']
export type FinNetWorth = Schemas['FinNetWorthOut']
export type AssetType = Schemas['AssetType']
export type FinTripRef = Schemas['FinTripRef']
export type FinTripMoney = Schemas['FinTripMoneyOut']
export type GraphWindow = 'regular' | 'year' | '6m' | '3m' | '1m' | '2w' | 'week' | 'today'

export type ItemFilters = { kind?: ItemKind; categoryId?: string; goalId?: string; assetId?: string; q?: string }

/** Every finance query lives under one key, so a single invalidation refreshes all views. */
export const finKeys = {
  all: ['module', 'finances'] as const,
  items: (f: ItemFilters) => ['module', 'finances', 'items', f] as const,
  item: (id: string) => ['module', 'finances', 'item', id] as const,
  categories: ['module', 'finances', 'categories'] as const,
  currencies: ['module', 'finances', 'currencies'] as const,
  settings: ['module', 'finances', 'settings'] as const,
  graph: (w: GraphWindow) => ['module', 'finances', 'graph', w] as const,
  reminders: ['module', 'finances', 'reminders'] as const,
  assets: (archived: boolean) => ['module', 'finances', 'assets', { archived }] as const,
  asset: (id: string) => ['module', 'finances', 'asset', id] as const,
  valuations: (id: string) => ['module', 'finances', 'valuations', id] as const,
  assetTypes: ['module', 'finances', 'asset-types'] as const,
  netWorth: ['module', 'finances', 'net-worth'] as const,
  tripOptions: ['module', 'finances', 'trips'] as const,
  tripMoney: (tripId: string) => ['module', 'finances', 'trip-money', tripId] as const,
}

/** The entity kind travelling publishes its trips under (core's entity slots and registry). */
export const TRIP_KIND = 'travelling.trip'

/** Also refreshes the calendar layer, whose keys start with ['module', 'finances']. */
export function invalidateFinanceViews(qc: QueryClient) {
  return qc.invalidateQueries({ queryKey: finKeys.all })
}

function useFinanceMutation<V, R = unknown>(fn: (vars: V) => Promise<R>) {
  const qc = useQueryClient()
  return useMutation({ mutationFn: fn, onSuccess: () => invalidateFinanceViews(qc) })
}

export function useFinanceSettings() {
  return useQuery({ queryKey: finKeys.settings, queryFn: () => api<Schemas['FinSettingsOut']>('/finances/settings') })
}

export function useUpdateFinanceSettings() {
  return useFinanceMutation((body: Schemas['FinSettingsIn']) =>
    api<Schemas['FinSettingsOut']>('/finances/settings', { method: 'PUT', json: body }),
  )
}

export function useCurrencies() {
  return useQuery({
    queryKey: finKeys.currencies,
    queryFn: () => api<string[]>('/finances/currencies'),
    staleTime: Infinity,
  })
}

export function useFinanceItems(filters: ItemFilters = {}) {
  const params = new URLSearchParams()
  if (filters.kind) params.set('kind', filters.kind)
  if (filters.categoryId) params.set('category_id', filters.categoryId)
  if (filters.goalId) params.set('goal_id', filters.goalId)
  if (filters.assetId) params.set('asset_id', filters.assetId)
  if (filters.q?.trim()) params.set('q', filters.q.trim())
  const qs = params.toString()
  return useQuery({
    queryKey: finKeys.items(filters),
    queryFn: () => api<FinItem[]>(`/finances/items${qs ? `?${qs}` : ''}`),
  })
}

export function useFinanceItem(id: string | undefined, initial?: FinItem) {
  return useQuery({
    queryKey: finKeys.item(id ?? ''),
    queryFn: () => api<FinItem>(`/finances/items/${id}`),
    enabled: !!id,
    initialData: initial,
    // The list it came from may be behind (e.g. trips bound from a trip dialog): always ask.
    refetchOnMount: 'always',
  })
}

export function useSaveItem(id?: string) {
  return useFinanceMutation((body: FinItemIn) =>
    id
      ? api<FinItem>(`/finances/items/${id}`, { method: 'PATCH', json: body })
      : api<FinItem>('/finances/items', { method: 'POST', json: body }),
  )
}

export function useDeleteItem() {
  return useFinanceMutation((id: string) => api<void>(`/finances/items/${id}`, { method: 'DELETE' }))
}

export function useCategories() {
  return useQuery({ queryKey: finKeys.categories, queryFn: () => api<FinCategory[]>('/finances/categories') })
}

export function useSaveCategory(id?: string) {
  return useFinanceMutation((body: FinCategoryIn) =>
    id
      ? api<FinCategory>(`/finances/categories/${id}`, { method: 'PATCH', json: body })
      : api<FinCategory>('/finances/categories', { method: 'POST', json: body }),
  )
}

export function useDeleteCategory() {
  return useFinanceMutation((id: string) => api<void>(`/finances/categories/${id}`, { method: 'DELETE' }))
}

export function useAddField(categoryId: string) {
  return useFinanceMutation((body: FinFieldIn) =>
    api<FinField>(`/finances/categories/${categoryId}/fields`, { method: 'POST', json: body }),
  )
}

export function useUpdateField(categoryId: string) {
  return useFinanceMutation(({ id, ...body }: Schemas['FinFieldUpdate'] & { id: string }) =>
    api<FinField>(`/finances/categories/${categoryId}/fields/${id}`, { method: 'PATCH', json: body }),
  )
}

export function useDeleteField(categoryId: string) {
  return useFinanceMutation((id: string) =>
    api<void>(`/finances/categories/${categoryId}/fields/${id}`, { method: 'DELETE' }),
  )
}

export function useCreateLink() {
  return useFinanceMutation((body: Schemas['FinLinkIn']) =>
    api<Schemas['FinLinkOut']>('/finances/links', { method: 'POST', json: body }),
  )
}

export function useDeleteLink() {
  return useFinanceMutation((id: string) => api<void>(`/finances/links/${id}`, { method: 'DELETE' }))
}

export function useFinanceGraph(window: GraphWindow) {
  return useQuery({
    queryKey: finKeys.graph(window),
    queryFn: () => api<FinGraph>(`/finances/graph?window=${window}`),
  })
}

export function useFinanceReminders() {
  return useQuery({ queryKey: finKeys.reminders, queryFn: () => api<FinReminder[]>('/finances/reminders') })
}

export function useMarkOccurrence() {
  return useFinanceMutation(
    ({ itemId, date, ...body }: Schemas['FinOccurrenceIn'] & { itemId: string; date: string }) =>
      api<Schemas['FinOccurrenceOut']>(`/finances/items/${itemId}/occurrences/${date}`, { method: 'PUT', json: body }),
  )
}

export function fetchFinanceCalendar(from: string, to: string) {
  return api<FinCalendarEntry[]>(`/finances/calendar?${new URLSearchParams({ from, to })}`)
}

export function useAssetTypes() {
  return useQuery({
    queryKey: finKeys.assetTypes,
    queryFn: () => api<FinAssetType[]>('/finances/asset-types'),
    staleTime: Infinity,
  })
}

export function useAssets({ archived = false }: { archived?: boolean } = {}) {
  return useQuery({
    queryKey: finKeys.assets(archived),
    queryFn: () => api<FinAsset[]>(`/finances/assets${archived ? '?archived=true' : ''}`),
  })
}

export function useAsset(id: string | undefined, initial?: FinAsset) {
  return useQuery({
    queryKey: finKeys.asset(id ?? ''),
    queryFn: () => api<FinAsset>(`/finances/assets/${id}`),
    enabled: !!id,
    initialData: initial,
  })
}

export function useSaveAsset(id?: string) {
  return useFinanceMutation((body: FinAssetIn | Schemas['FinAssetUpdate']) =>
    id
      ? api<FinAsset>(`/finances/assets/${id}`, { method: 'PATCH', json: body })
      : api<FinAsset>('/finances/assets', { method: 'POST', json: body }),
  )
}

export function useDeleteAsset() {
  return useFinanceMutation((id: string) => api<void>(`/finances/assets/${id}`, { method: 'DELETE' }))
}

export function useValuations(assetId: string | undefined) {
  return useQuery({
    queryKey: finKeys.valuations(assetId ?? ''),
    queryFn: () => api<FinValuation[]>(`/finances/assets/${assetId}/valuations`),
    enabled: !!assetId,
  })
}

export function useDeleteValuation(assetId: string) {
  return useFinanceMutation((valuationId: string) =>
    api<void>(`/finances/assets/${assetId}/valuations/${valuationId}`, { method: 'DELETE' }),
  )
}

/** What the user owns minus what they owe: kept apart from incomes and expenses. */
export function useNetWorth() {
  return useQuery({ queryKey: finKeys.netWorth, queryFn: () => api<FinNetWorth>('/finances/net-worth') })
}

/**
 * Trips to bind items to; only asked for while the travelling module is enabled. Trips change
 * in another module, which can't refresh finance queries, so every mount asks again.
 */
export function useTripOptions(enabled: boolean) {
  return useQuery({
    queryKey: finKeys.tripOptions,
    queryFn: () => api<FinTripRef[]>('/finances/trips'),
    enabled,
    refetchOnMount: 'always',
  })
}

/** A trip's items and totals; refetched on mount for the same reason as useTripOptions. */
export function useTripMoney(tripId: string | undefined) {
  return useQuery({
    queryKey: finKeys.tripMoney(tripId ?? ''),
    queryFn: () => api<FinTripMoney>(`/finances/trips/${tripId}/money`),
    enabled: !!tripId,
    refetchOnMount: 'always',
  })
}

/** Replaces the incomes and expenses bound to a trip, then refreshes every finance view. */
export async function saveTripItems(qc: QueryClient, tripId: string, itemIds: string[]) {
  const out = await api<FinTripMoney>(`/finances/trips/${tripId}/items`, { method: 'PUT', json: { item_ids: itemIds } })
  await invalidateFinanceViews(qc)
  return out
}
