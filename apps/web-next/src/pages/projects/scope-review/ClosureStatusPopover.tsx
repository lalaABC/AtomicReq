import { Button, HStack, StatusDot, Text, VStack } from '@astryxdesign/core'
import { Divider } from '@astryxdesign/core/Divider'
import { formatReviewTime } from './closureSignals'

export function ClosureStatusPopoverContent({
  statusKind,
  pendingEstimateCount,
  summary,
  reviewedAt,
  displayIssuesCount,
  revisionLocked,
  onClosePopover,
  onOpenDrawer,
  onStartReview,
  onEstimatePending,
  onContinueToPrototype,
}: {
  statusKind: string
  pendingEstimateCount: number
  summary?: string
  reviewedAt?: string
  displayIssuesCount: number
  revisionLocked: boolean
  onClosePopover: () => void
  onOpenDrawer: () => void
  onStartReview: () => void
  onEstimatePending: () => void
  onContinueToPrototype?: () => void
}) {
  if (statusKind === 'closed') {
    const waitingEstimate = pendingEstimateCount > 0
    return (
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" gap={2}>
          <HStack gap={2} vAlign="center">
            <StatusDot
              variant={waitingEstimate ? 'warning' : 'success'}
              label={waitingEstimate ? '待评估工时' : '已闭环 · 已评估'}
            />
            <Text type="body" weight="semibold">
              {waitingEstimate ? '逻辑已闭环 · 待评估工时' : '逻辑已闭环'}
            </Text>
          </HStack>
          {reviewedAt && (
            <Text type="supporting" color="secondary">
              {formatReviewTime(reviewedAt)}
            </Text>
          )}
        </HStack>
        <Text type="body" wordBreak="break-word">
          {waitingEstimate
            ? `方案逻辑已通过闭环审查，仍有 ${pendingEstimateCount} 项库外共创功能待评估五岗位工时。`
            : summary || '当前功能清单、业务流程、规则与共创工时已全部就绪。'}
        </Text>
        <Divider />
        <HStack hAlign="end" gap={2} wrap="wrap">
          <Button
            label="查看详情"
            size="sm"
            variant="secondary"
            onClick={() => {
              onClosePopover()
              onOpenDrawer()
            }}
          />
          {waitingEstimate && !revisionLocked ? (
            <Button
              label={`立即评估 (${pendingEstimateCount})`}
              size="sm"
              variant="primary"
              onClick={() => {
                onClosePopover()
                onEstimatePending()
              }}
            />
          ) : (
            onContinueToPrototype && (
              <Button
                label="生成页面原型"
                size="sm"
                variant="primary"
                onClick={() => {
                  onClosePopover()
                  onContinueToPrototype()
                }}
              />
            )
          )}
        </HStack>
      </VStack>
    )
  }

  return (
    <VStack gap={3}>
      <HStack gap={2} vAlign="center">
        <StatusDot variant="warning" label="待复审评估" />
        <Text type="body" weight="semibold">
          方案已修改，待确认后复审评估
        </Text>
      </HStack>
      <Text type="supporting" wordBreak="break-word">
        请确认新增或调整的功能逻辑均已完善，再点击统一复审并评估共创工时。
      </Text>
      <Divider />
      <HStack hAlign="end" gap={2} wrap="wrap">
        <Button
          label={displayIssuesCount > 0 ? '继续补缺口' : '打开审查面板'}
          size="sm"
          variant="secondary"
          onClick={() => {
            onClosePopover()
            onOpenDrawer()
          }}
        />
        {!revisionLocked && (
          <Button
            label={
              pendingEstimateCount > 0 ? '复审并评估工时' : '确认无误，复审'
            }
            size="sm"
            variant="primary"
            onClick={() => {
              onClosePopover()
              onStartReview()
            }}
          />
        )}
      </HStack>
    </VStack>
  )
}
