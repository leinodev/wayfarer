import type { ModuleManifest } from '@/modules/types'

import { calendarLayer } from './calendarLayer'
import { FinancesPage } from './FinancesPage'
import { GoalMoney } from './GoalMoney'
import { TodayBills } from './TodayBills'
import { TripMoney } from './TripMoney'
import { TripMoneyFields } from './TripMoneyFields'

const manifest: ModuleManifest = {
  Page: FinancesPage,
  TodayPanel: TodayBills,
  GoalPanel: GoalMoney,
  EntityFormSection: TripMoneyFields,
  EntityPanel: TripMoney,
  calendarLayer,
}

export default manifest
