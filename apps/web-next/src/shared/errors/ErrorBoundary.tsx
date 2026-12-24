import { Component, type ErrorInfo, type ReactNode } from 'react'
import { FeedbackState } from '../ui/FeedbackState'
import { hasResetKeyChanged } from './feedback-model'

export type ErrorBoundaryScope = 'app' | 'feature'

type ErrorBoundaryFallbackArgs = {
  error: Error
  errorInfo: ErrorInfo | null
  reset: () => void
}

type ErrorBoundaryProps = {
  children: ReactNode
  scope: ErrorBoundaryScope
  resetKeys?: readonly unknown[]
  safeHref?: string
  safeLabel?: string
  fallback?: (args: ErrorBoundaryFallbackArgs) => ReactNode
  onError?: (error: Error, errorInfo: ErrorInfo) => void
}

type ErrorBoundaryState = {
  error: Error | null
  errorInfo: ErrorInfo | null
}

function asError(cause: unknown): Error {
  return cause instanceof Error ? cause : new Error(String(cause))
}

export class ErrorBoundary extends Component<
  ErrorBoundaryProps,
  ErrorBoundaryState
> {
  state: ErrorBoundaryState = { error: null, errorInfo: null }

  static getDerivedStateFromError(cause: unknown): ErrorBoundaryState {
    return { error: asError(cause), errorInfo: null }
  }

  componentDidCatch(error: Error, errorInfo: ErrorInfo) {
    this.setState({ error, errorInfo })
    this.props.onError?.(error, errorInfo)
  }

  componentDidUpdate(previousProps: ErrorBoundaryProps) {
    if (
      this.state.error &&
      hasResetKeyChanged(previousProps.resetKeys, this.props.resetKeys)
    )
      this.reset()
  }

  private reset = () => {
    this.setState({ error: null, errorInfo: null })
  }

  render() {
    if (!this.state.error) return this.props.children
    const fallbackArgs: ErrorBoundaryFallbackArgs = {
      error: this.state.error,
      errorInfo: this.state.errorInfo,
      reset: this.reset,
    }
    if (this.props.fallback) return this.props.fallback(fallbackArgs)

    const appFailure = this.props.scope === 'app'
    return (
      <FeedbackState
        status="request-error"
        title={appFailure ? '应用暂时无法显示' : '此功能暂时无法显示'}
        description={
          appFailure
            ? '可以重试当前应用，或返回安全入口。'
            : '可以重新加载此功能，或返回安全入口。'
        }
        error={this.state.error}
        componentStack={this.state.errorInfo?.componentStack ?? undefined}
        onRetry={this.reset}
        safeHref={this.props.safeHref}
        safeLabel={this.props.safeLabel || '返回安全入口'}
      />
    )
  }
}
