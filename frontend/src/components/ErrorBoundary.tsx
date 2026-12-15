import { Component, type ReactNode } from 'react'
import { Button, Note } from './ui'

/** Keeps the menu usable if one page fails to draw. */
export default class ErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false }
  static getDerivedStateFromError() { return { failed: true } }
  render() {
    if (!this.state.failed) return this.props.children
    return <Note tone="bad"><p>This page couldn't be shown. Your data isn't affected.</p><Button className="mt-3" onClick={() => this.setState({ failed: false })}>Try again</Button></Note>
  }
}
