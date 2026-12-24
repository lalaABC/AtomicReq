import {
  Button,
  EmptyState,
  HStack,
  Spinner,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { type ReactNode, useEffect, useId, useRef } from 'react'
import {
  diagnosticText,
  errorMessage,
  FEEDBACK_VARIANTS,
  type FeedbackStatus,
  feedbackCopy,
} from '../errors/feedback-model'

export type { FeedbackStatus } from '../errors/feedback-model'

type FeedbackStateProps = {
  status: FeedbackStatus
  title?: string
  description?: string
  loadingLabel?: string
  error?: unknown
  componentStack?: string
  onRetry?: () => unknown
  isRetrying?: boolean
  onClearFilters?: () => void
  safeHref?: string
  safeLabel?: string
  onSafeEntry?: () => void
  previousContent?: ReactNode
  autoFocus?: boolean
  focusKey?: string | number
}

function Actions({
  onRetry,
  isRetrying,
  onClearFilters,
  safeHref,
  safeLabel,
  onSafeEntry,
}: Pick<
  FeedbackStateProps,
  | 'onRetry'
  | 'isRetrying'
  | 'onClearFilters'
  | 'safeHref'
  | 'safeLabel'
  | 'onSafeEntry'
>) {
  const runRetry = async () => {
    try {
      await onRetry?.()
    } catch {
      return
    }
  }
  const hasAction =
    Boolean(onRetry) ||
    Boolean(onClearFilters) ||
    Boolean(safeHref) ||
    Boolean(onSafeEntry)
  if (!hasAction) return null

  return (
    <HStack gap={2} wrap="wrap">
      {onRetry && (
        <Button
          label="重新加载"
          variant="secondary"
          size="sm"
          isLoading={isRetrying}
          clickAction={runRetry}
        />
      )}
      {onClearFilters && (
        <Button
          label="清空筛选"
          variant="secondary"
          size="sm"
          onClick={onClearFilters}
        />
      )}
      {(safeHref || onSafeEntry) && (
        <Button
          label={safeLabel || '返回安全入口'}
          variant="secondary"
          size="sm"
          href={safeHref}
          onClick={onSafeEntry}
        />
      )}
    </HStack>
  )
}

function DiagnosticDetails({
  error,
  componentStack,
}: Pick<FeedbackStateProps, 'error' | 'componentStack'>) {
  const details = diagnosticText(error, componentStack)
  if (!details) return null
  return (
    <details>
      <summary>查看诊断信息</summary>
      <Text type="code" wordBreak="break-word">
        {details}
      </Text>
    </details>
  )
}

export function FeedbackState({
  status,
  title,
  description,
  loadingLabel,
  error,
  componentStack,
  onRetry,
  isRetrying,
  onClearFilters,
  safeHref,
  safeLabel,
  onSafeEntry,
  previousContent,
  autoFocus = status !== 'loading',
  focusKey,
}: FeedbackStateProps) {
  const copy = feedbackCopy(status)
  const resolvedTitle = title || copy.title
  const message = errorMessage(error)
  const resolvedDescription =
    description ||
    (status === 'request-error' && message ? message : copy.description)
  const regionRef = useRef<HTMLElement>(null)
  const regionId = useId()

  // biome-ignore lint/correctness/useExhaustiveDependencies: effect 只读 ref，focusKey/status 是内容变化后重新聚焦的故意触发器，删掉会改变副作用时机
  useEffect(() => {
    if (!autoFocus) return
    regionRef.current?.focus({ preventScroll: true })
  }, [autoFocus, focusKey, status])

  const regionProps = {
    ref: regionRef,
    id: regionId,
    tabIndex: -1,
    'aria-label': resolvedTitle,
    'data-feedback-state': status,
  } as const

  const variant = FEEDBACK_VARIANTS[status]

  if (variant === 'loading')
    return (
      <VStack
        {...regionProps}
        role="status"
        aria-live="polite"
        hAlign="center"
        padding={10}
      >
        <Spinner label={loadingLabel || resolvedTitle} />
      </VStack>
    )

  if (variant === 'empty')
    return (
      <VStack {...regionProps} role="region">
        <EmptyState
          title={resolvedTitle}
          description={resolvedDescription}
          actions={
            <Actions
              onRetry={onRetry}
              isRetrying={isRetrying}
              onClearFilters={onClearFilters}
              safeHref={safeHref}
              safeLabel={safeLabel}
              onSafeEntry={onSafeEntry}
            />
          }
        />
      </VStack>
    )

  const bannerStatus = status === 'forbidden' ? 'warning' : 'error'
  const banner = (
    <Banner
      status={bannerStatus}
      title={resolvedTitle}
      description={resolvedDescription}
      role={status === 'forbidden' ? 'status' : 'alert'}
      collapsible={false}
      endContent={
        <Actions
          onRetry={onRetry}
          isRetrying={isRetrying}
          onClearFilters={onClearFilters}
          safeHref={safeHref}
          safeLabel={safeLabel}
          onSafeEntry={onSafeEntry}
        />
      }
    >
      <DiagnosticDetails error={error} componentStack={componentStack} />
    </Banner>
  )

  if (!previousContent)
    return (
      <VStack {...regionProps} role="region">
        {banner}
      </VStack>
    )

  return (
    <VStack {...regionProps} role="region" gap={3}>
      {banner}
      <VStack gap={2} aria-label="已保留内容">
        {previousContent}
      </VStack>
    </VStack>
  )
}
