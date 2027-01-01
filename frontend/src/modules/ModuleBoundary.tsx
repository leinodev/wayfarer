import { Component, type ReactNode } from 'react'

type Props = { moduleId: string; fallback?: ReactNode; children: ReactNode }

/** A module that throws (or fails to load) disappears instead of taking the page down. */
export class ModuleBoundary extends Component<Props, { failed: boolean }> {
  state = { failed: false }

  static getDerivedStateFromError() {
    return { failed: true }
  }

  componentDidCatch(error: unknown) {
    console.error('module_failed', this.props.moduleId, error)
  }

  render() {
    return this.state.failed ? (this.props.fallback ?? null) : this.props.children
  }
}
