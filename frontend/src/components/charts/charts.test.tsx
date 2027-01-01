import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'

import { BurnupChart } from './BurnupChart'
import { CalendarHeatmap } from './CalendarHeatmap'
import { divergingColor, heatBucket, NEUTRAL, SEQUENTIAL } from './chartTheme'
import { CorrelationMatrix } from './CorrelationMatrix'
import { GroupBreakdown } from './GroupBreakdown'
import { HabitBars } from './HabitBars'
import { KpiTile } from './KpiTile'
import { TrendLines } from './TrendLines'
import { WeekdayBars } from './WeekdayBars'

describe('chartTheme', () => {
  it('buckets magnitude into a single-hue sequential scale', () => {
    expect(heatBucket(0, 5)).toBe(0)
    expect(heatBucket(1, 8)).toBe(1)
    expect(heatBucket(5, 5)).toBe(SEQUENTIAL.length - 1)
    expect(heatBucket(3, 0)).toBe(0)
  })

  it('diverges from a neutral gray midpoint to red and green', () => {
    expect(divergingColor(0)).toBe(NEUTRAL)
    expect(divergingColor(1)).toBe('#34c384')
    expect(divergingColor(-1)).toBe('#e5484d')
    expect(divergingColor(null)).toBe('transparent')
  })
})

describe('KpiTile', () => {
  it('shows the value and a worded change', () => {
    render(<KpiTile label="Habit completion" value="68%" delta={0.12} deltaFormat="points" />)
    expect(screen.getByText('68%')).toBeInTheDocument()
    expect(screen.getByText('▲ 12 pts')).toBeInTheDocument()
    expect(screen.getByText('up 12 points vs the previous period')).toHaveClass('sr-only')
  })

  it('handles a drop and a missing value', () => {
    render(<KpiTile label="On track" value={null} delta={-0.05} deltaFormat="points" />)
    expect(screen.getByText('—')).toBeInTheDocument()
    expect(screen.getByText('▼ 5 pts')).toBeInTheDocument()
  })
})

describe('CalendarHeatmap', () => {
  it('draws one labelled cell per day', () => {
    const days = [
      { date: '2026-10-10', count: 0, value: 0 },
      { date: '2026-10-11', count: 1, value: 0.1 },
      { date: '2026-10-12', count: 3, value: 0.45 },
    ]
    render(<CalendarHeatmap days={days} />)
    const cells = screen.getAllByRole('img', { name: /^Oct/ })
    expect(cells).toHaveLength(3)
    expect(screen.getByRole('img', { name: 'Oct 12: 3 goals moved' })).toBeInTheDocument()
    expect(screen.getByRole('img', { name: 'Oct 10: nothing logged' })).toBeInTheDocument()
  })

  it('lets a day be picked by click or keyboard when selectable', async () => {
    const onSelect = vi.fn()
    const days = [
      { date: '2026-10-10', count: 0, value: 0 },
      { date: '2026-10-11', count: 1, value: 1 },
    ]
    const user = userEvent.setup()
    render(<CalendarHeatmap days={days} onSelect={onSelect} />)
    const cell = screen.getByRole('button', { name: 'Oct 11: 1 goal moved' })
    await user.click(cell)
    expect(onSelect).toHaveBeenCalledWith('2026-10-11')
    screen.getByRole('button', { name: 'Oct 10: nothing logged' }).focus()
    await user.keyboard('{Enter}')
    expect(onSelect).toHaveBeenLastCalledWith('2026-10-10')
  })
})

describe('CorrelationMatrix', () => {
  it('is a real table with values and sample sizes', () => {
    render(
      <CorrelationMatrix
        labels={['Workout', 'Productivity']}
        matrix={[[1, 0.45], [0.45, 1]]}
        n={[[80, 80], [80, 10]]}
      />,
    )
    const table = screen.getByRole('table', { name: /how things move together/i })
    expect(within(table).getByRole('columnheader', { name: 'Productivity' })).toBeInTheDocument()
    expect(within(table).getByRole('cell', { name: 'Workout × Productivity: ρ 0.45, 80 days' })).toHaveTextContent('0.45')
    expect(within(table).getByRole('cell', { name: 'Productivity × Productivity: not enough data' })).toBeInTheDocument()
  })

  it('says when there is nothing to correlate', () => {
    render(<CorrelationMatrix labels={[]} matrix={[]} n={[]} />)
    expect(screen.getByText(/log a few habits and check-ins/i)).toBeInTheDocument()
  })
})

describe('chart data tables (screen-reader alternatives)', () => {
  it('burn-up', () => {
    render(
      <BurnupChart
        unit="applications"
        target={10}
        deadline="2026-10-19"
        points={[
          { date: '2026-10-10', actual: 2, ideal: 0 },
          { date: '2026-10-14', actual: 5, ideal: 4.4 },
          { date: '2026-10-19', actual: null, ideal: 10 },
        ]}
      />,
    )
    const table = screen.getByRole('table', { name: /progress over time/i })
    expect(within(table).getAllByRole('row')).toHaveLength(4)
    expect(within(table).getByRole('row', { name: /Oct 14/ })).toHaveTextContent('5')
  })

  it('habit bars', () => {
    render(
      <HabitBars
        habits={[
          {
            goal_id: 'g1', title: 'Gym', cadence: 'weekly', target: 3,
            periods: [
              { start: '2026-09-28', end: '2026-10-04', done: 3, met: true, partial: false },
              { start: '2026-10-05', end: '2026-10-11', done: 1, met: false, partial: false },
            ],
          },
        ]}
      />,
    )
    expect(screen.getByRole('heading', { name: 'Gym' })).toBeInTheDocument()
    const table = screen.getByRole('table', { name: /Gym periods/ })
    expect(table).toHaveTextContent('met')
    expect(table).toHaveTextContent('missed')
  })

  it('weekday bars', () => {
    render(<WeekdayBars values={[1, 0.9, 0.8, 0.8, 0, 0.5, 0.6]} />)
    expect(screen.getByRole('row', { name: /Fri/ })).toHaveTextContent('0%')
  })

  it('trend lines name every series', () => {
    render(
      <TrendLines
        metrics={['mood', 'stress']}
        rows={[
          { date: '2026-10-13', mood_avg: 3.2, stress_avg: 2.1 },
          { date: '2026-10-14', mood_avg: 3.4, stress_avg: null },
        ]}
      />,
    )
    expect(screen.getByText('Mood')).toBeInTheDocument()
    expect(screen.getByText('Stress')).toBeInTheDocument()
    expect(screen.getByRole('row', { name: /Oct 14/ })).toHaveTextContent('3.4')
  })
})

describe('GroupBreakdown', () => {
  it('lists groups by average progress', () => {
    render(
      <GroupBreakdown
        groups={[
          { id: 'a', name: 'Health', avg_progress: 0.4 },
          { id: 'b', name: 'Internship', avg_progress: 0.75 },
          { id: 'c', name: 'Empty', avg_progress: null },
        ]}
      />,
    )
    const items = screen.getAllByRole('listitem')
    expect(items.map((i) => i.textContent)).toEqual(['Internship75%', 'Health40%'])
  })
})

describe('DataTable', () => {
  it('hides via a wrapper, because tables ignore sr-only sizing and would stretch the page', async () => {
    const { DataTable } = await import('./DataTable')
    render(<DataTable caption="Data" columns={['A', 'B']} rows={[['x', 1]]} />)
    const table = screen.getByRole('table', { name: 'Data' })
    expect(table).not.toHaveClass('sr-only')
    expect(table.parentElement).toHaveClass('sr-only')
  })
})
