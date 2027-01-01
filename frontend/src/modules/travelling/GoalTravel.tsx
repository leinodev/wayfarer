import { MapPin } from 'lucide-react'
import { useId } from 'react'
import { Link } from 'react-router'

import { Card } from '@/components/ui/Card'
import { formatDate } from '@/lib/format'

import { placeLabel, useGoalTravel } from './api'

/** Goal detail panel: the goal's place and its trips. Hidden when it has neither. */
export function GoalTravel({ goalId }: { goalId: string }) {
  const travel = useGoalTravel(goalId)
  const id = useId()
  const data = travel.data
  if (!data || (!data.place && data.trips.length === 0)) return null

  return (
    <Card className="p-4">
      <section aria-labelledby={id} className="flex flex-col gap-2">
        <div className="flex items-baseline gap-3">
          <h2 id={id} className="text-sm font-semibold">
            Travel
          </h2>
          {data.place && (
            <span className="flex items-center gap-1 text-sm text-fg-muted">
              <MapPin aria-hidden className="size-3.5" />
              {placeLabel(data.place)}
            </span>
          )}
          <Link to="/travelling" className="ml-auto text-sm font-medium text-green-400 hover:text-green-300">
            Open the globe
          </Link>
        </div>
        {data.trips.length > 0 && (
          <ul className="flex flex-col text-sm">
            {data.trips.map((t) => (
              <li key={t.id} className="flex gap-3 py-1">
                <Link to={`/travelling?trip=${t.id}`} className="truncate hover:text-green-300">
                  {t.title}
                </Link>
                <span className="text-fg-muted">
                  {formatDate(t.start_date)} – {formatDate(t.end_date)}
                </span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </Card>
  )
}
