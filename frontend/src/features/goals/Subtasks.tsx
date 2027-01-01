import { Plus } from 'lucide-react'
import { useId, useState } from 'react'
import { useNavigate } from 'react-router'

import { Button } from '@/components/ui/Button'
import { Card } from '@/components/ui/Card'

import type { GoalDetail } from './api'
import { GoalCard } from './GoalCard'
import { GoalDialog } from './GoalDialog'

export function Subtasks({ goal, today }: { goal: GoalDetail; today: string }) {
  const headingId = useId()
  const navigate = useNavigate()
  const [adding, setAdding] = useState(false)
  return (
    <section aria-labelledby={headingId}>
      <Card className="flex flex-col gap-3">
        <div className="flex items-center justify-between gap-3">
          <h2 id={headingId} className="text-sm font-medium text-fg-muted">
            Subtasks
            {goal.children.length > 0 && <span className="ml-2 tabular">{goal.children.length}</span>}
          </h2>
          <Button variant="secondary" size="sm" onClick={() => setAdding(true)}>
            <Plus aria-hidden className="size-4" />
            Add subtask
          </Button>
        </div>
        {goal.children.length > 0 ? (
          <ul role="list" className="flex flex-col gap-2">
            {goal.children.map((child) => (
              <li key={child.id}>
                <GoalCard goal={child} today={today} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-fg-muted">Break this goal into smaller goals.</p>
        )}
      </Card>
      <GoalDialog
        open={adding}
        defaultGroupId={goal.group_id}
        defaultParent={{ id: goal.id, title: goal.title }}
        onClose={() => setAdding(false)}
        onCreated={(created) => navigate(`/goals/${created.id}`)}
      />
    </section>
  )
}
