import type { ModuleManifest } from '@/modules/types'

import { GoalTravel } from './GoalTravel'
import { GoalTravelFields } from './GoalTravelFields'
import { TravellingPage } from './TravellingPage'

const manifest: ModuleManifest = { Page: TravellingPage, GoalPanel: GoalTravel, GoalFormSection: GoalTravelFields }

export default manifest
