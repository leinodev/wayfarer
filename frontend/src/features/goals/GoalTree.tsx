import { ChevronRight } from 'lucide-react'
import { useState } from 'react'

import { cn } from '@/lib/cn'

import type { Goal } from './api'
import { GoalCard } from './GoalCard'
import { buildForest, type TreeNode } from './hierarchy'

/** A group's goals with their subtasks nested below them. Every level starts expanded. */
export function GoalTree({ goals, today }: { goals: Goal[]; today: string }) {
  const [collapsed, setCollapsed] = useState<Set<string>>(new Set())
  const toggle = (id: string) =>
    setCollapsed((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  return (
    <ul role="list" className="flex flex-col gap-3">
      {buildForest(goals).map((node) => (
        <TreeItem key={node.goal.id} node={node} today={today} collapsed={collapsed} onToggle={toggle} />
      ))}
    </ul>
  )
}

function TreeItem({
  node,
  today,
  collapsed,
  onToggle,
}: {
  node: TreeNode<Goal>
  today: string
  collapsed: Set<string>
  onToggle: (id: string) => void
}) {
  const { goal, children } = node
  const open = !collapsed.has(goal.id)
  return (
    <li className="flex flex-col gap-2">
      <div className="flex items-start gap-1">
        {children.length > 0 ? (
          // A sibling of the card, never inside it: the card is itself a link.
          <button
            type="button"
            aria-expanded={open}
            aria-label={`${open ? 'Collapse' : 'Expand'} ${goal.title}`}
            onClick={() => onToggle(goal.id)}
            className="mt-4 rounded-md p-1 text-fg-muted hover:bg-surface-2 hover:text-fg"
          >
            <ChevronRight aria-hidden className={cn('size-4 transition-transform', open && 'rotate-90')} />
          </button>
        ) : (
          <span aria-hidden className="w-6 shrink-0" />
        )}
        <div className="min-w-0 flex-1">
          <GoalCard goal={goal} today={today} hiddenSubtasks={open ? 0 : children.length} />
        </div>
      </div>
      {open && children.length > 0 && (
        <ul role="list" className="ml-3 flex flex-col gap-2 border-l border-border pl-4">
          {children.map((child) => (
            <TreeItem key={child.goal.id} node={child} today={today} collapsed={collapsed} onToggle={onToggle} />
          ))}
        </ul>
      )}
    </li>
  )
}
