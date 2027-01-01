/** Test data builders for the finances module (used only by its tests). */
import type { Schemas } from '@/api/client'

let seq = 0
const id = () => `00000000-0000-4000-9000-${String(++seq).padStart(12, '0')}`

export function makeFinField(over: Partial<Schemas['FinFieldOut']> = {}): Schemas['FinFieldOut'] {
  return { id: id(), key: `field-${seq}`, label: 'Field', type: 'text', options: null, required: false, sort_order: 0, ...over }
}

export function makeFinCategory(over: Partial<Schemas['FinCategoryOut']> = {}): Schemas['FinCategoryOut'] {
  return {
    id: id(),
    name: 'Housing',
    color: 'sky',
    applies_to: 'both',
    default_frequency: null,
    default_reminder_days: null,
    sort_order: 0,
    fields: [],
    item_count: 0,
    ...over,
  }
}

export function makeFinItem(over: Partial<Schemas['FinItemOut']> = {}): Schemas['FinItemOut'] {
  return {
    id: id(),
    kind: 'expense',
    title: 'Rent',
    amount: 900,
    currency: 'EUR',
    frequency: 'monthly',
    start_date: '2026-01-01',
    end_date: null,
    reminder_days: [],
    goal_id: null,
    goal: null,
    goal_missing: false,
    asset_id: null,
    asset: null,
    notes: '',
    field_values: {},
    archived: false,
    categories: [],
    funded_by: [],
    funds: [],
    next_occurrence: '2026-12-01',
    amount_base: 900,
    monthly_base: 900,
    trips: [],
    ...over,
  }
}

export function makeTripRef(over: Partial<Schemas['FinTripRef']> = {}): Schemas['FinTripRef'] {
  return { id: id(), title: 'Dubai', start_date: '2026-05-03', end_date: '2026-05-09', ...over }
}

export function makeTripMoney(over: Partial<Schemas['FinTripMoneyOut']> = {}): Schemas['FinTripMoneyOut'] {
  return { trip_id: id(), base_currency: 'EUR', spent: 0, earned: 0, missing_rates: 0, items: [], ...over }
}

export function makeFinAsset(over: Partial<Schemas['FinAssetOut']> = {}): Schemas['FinAssetOut'] {
  return {
    id: id(),
    type: 'current_account',
    liability: false,
    name: 'Main account',
    currency: 'EUR',
    value: null,
    value_on: null,
    value_base: null,
    acquired_on: null,
    acquired_price: null,
    goal_id: null,
    goal: null,
    goal_missing: false,
    details: {},
    notes: '',
    archived: false,
    items: [],
    monthly_income_base: 0,
    monthly_expense_base: 0,
    monthly_net_base: 0,
    ...over,
  }
}

/** A few real types, shaped like GET /finances/asset-types. */
export const ASSET_TYPES: Schemas['FinAssetTypeOut'][] = [
  {
    type: 'current_account',
    label: 'Current account',
    group: 'Cash and banking',
    liability: false,
    fields: [
      { key: 'institution', label: 'Bank or provider', type: 'text', options: null, hint: null },
      { key: 'last4', label: 'Last 4 digits', type: 'text', options: null, hint: 'Only the last four digits, never the full number' },
    ],
  },
  {
    type: 'real_estate',
    label: 'Real estate',
    group: 'Property',
    liability: false,
    fields: [
      { key: 'kind', label: 'Kind', type: 'select', options: ['Flat', 'House', 'Land', 'Commercial', 'Other'], hint: null },
      { key: 'location', label: 'Location', type: 'text', options: null, hint: null },
      { key: 'area', label: 'Area, m²', type: 'number', options: null, hint: null },
    ],
  },
  {
    type: 'mortgage',
    label: 'Mortgage',
    group: 'Liabilities',
    liability: true,
    fields: [{ key: 'lender', label: 'Lender', type: 'text', options: null, hint: null }],
  },
]
