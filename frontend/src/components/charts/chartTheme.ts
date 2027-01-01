import { format } from 'date-fns'

import { parseISODate } from '@/lib/dates'

/**
 * Chart colours. The only place chart code gets colour from.
 * Surfaces/ink mirror styles/theme.css; series hues were checked with the dataviz
 * palette validator against the dark surface (#111815): lightness band, chroma,
 * CVD separation (worst adjacent ΔE 8.4) and contrast all pass.
 */
export const COLORS = {
  surface: '#111815',
  grid: '#27342e',
  gridStrong: '#35453d', // --color-border-strong
  axis: '#93a69c',
  faint: '#5f7168',
  ink: '#e3ece7',
  green: '#34c384',
  sky: '#5aa9e6', // --color-sky
  greenSoft: '#5adba0',
  red: '#e5484d',
  redSoft: '#f27577',
}

/** Diverging midpoint: a true neutral gray, never a hue. */
export const NEUTRAL = '#3a3a37'

/** Sequential (magnitude) scale: one hue, brightening with value. Index 0 = nothing. */
export const SEQUENTIAL = ['#17201c', '#12432f', '#23a06a', '#34c384', '#8be8bc']

export type Metric = 'mood' | 'energy' | 'stress' | 'productivity' | 'sleep_hours'

/** Categorical slots in fixed order (validated); colour follows the metric, never its rank. */
export const SERIES: Record<Metric, string> = {
  mood: '#3987e5',
  energy: '#d95926',
  stress: '#199e70',
  productivity: '#c98500',
  sleep_hours: '#3987e5',
}

export const METRIC_LABEL: Record<Metric, string> = {
  mood: 'Mood',
  energy: 'Energy',
  stress: 'Stress',
  productivity: 'Productivity',
  sleep_hours: 'Sleep',
}

export function heatBucket(value: number, max: number): number {
  if (value <= 0 || max <= 0) return 0
  return Math.min(SEQUENTIAL.length - 1, Math.max(1, Math.ceil((value / max) * (SEQUENTIAL.length - 1))))
}

function mix(a: string, b: string, t: number): string {
  const channel = (hex: string, i: number) => parseInt(hex.slice(1 + i * 2, 3 + i * 2), 16)
  const out = [0, 1, 2].map((i) => Math.round(channel(a, i) + (channel(b, i) - channel(a, i)) * t))
  return `#${out.map((c) => c.toString(16).padStart(2, '0')).join('')}`
}

/** Correlation colour: red (negative) ← neutral gray (0) → green (positive). */
export function divergingColor(value: number | null): string {
  if (value == null || Number.isNaN(value)) return 'transparent'
  const t = Math.min(1, Math.abs(value))
  return value >= 0 ? mix(NEUTRAL, COLORS.green, t) : mix(NEUTRAL, COLORS.red, t)
}

export const shortDate = (iso: string) => format(parseISODate(iso), 'MMM d')

/** Recessive axes and grid, shared by every Recharts chart. */
export const axisProps = {
  stroke: COLORS.grid,
  tick: { fill: COLORS.axis, fontSize: 11 },
  tickLine: false,
  axisLine: false,
} as const

export const tooltipProps = {
  contentStyle: {
    background: '#17201c',
    border: `1px solid ${COLORS.grid}`,
    borderRadius: 8,
    color: COLORS.ink,
    fontSize: 12,
  },
  labelStyle: { color: COLORS.axis },
  cursor: { stroke: COLORS.faint, strokeDasharray: '3 3' },
} as const

/** A number for tables and tooltips; missing values show as an em dash. */
export const dash = (v: number | null | undefined, digits = 1) =>
  v == null ? '—' : String(Math.round(v * 10 ** digits) / 10 ** digits)
