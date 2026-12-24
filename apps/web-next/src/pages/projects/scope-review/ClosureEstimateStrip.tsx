import { Button, HStack, StatusDot, Text, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import type {
  BatchEstimateFailure,
  BatchEstimateResult,
} from '../../../api/scopeReadiness'

export function ClosureEstimateStrip({
  pendingCount,
  isClosed,
  isLocked,
  isBusy,
  lastEstimation,
  estimationError,
  onEstimatePending,
}: {
  pendingCount: number
  isClosed: boolean
  isLocked: boolean
  isBusy: boolean
  lastEstimation: BatchEstimateResult | null
  estimationError: unknown
  onEstimatePending: () => void
}) {
  const failedItems: BatchEstimateFailure[] = lastEstimation?.failed ?? []
  const estimatedCount = lastEstimation?.estimated_count ?? 0

  if (
    pendingCount === 0 &&
    estimatedCount === 0 &&
    failedItems.length === 0 &&
    !estimationError
  ) {
    return null
  }

  return (
    <VStack gap={2}>
      {pendingCount > 0 && (
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <HStack gap={2} vAlign="center">
            <StatusDot variant="warning" label="待评估工时" />
            <Text type="supporting" hasTabularNumbers>
              {isClosed
                ? `逻辑已闭环，仍有 ${pendingCount} 项库外共创功能待评估工时`
                : `共 ${pendingCount} 项库外共创功能暂未评估工时，将在逻辑闭环后统一生成`}
            </Text>
          </HStack>
          {isClosed && !isLocked && (
            <Button
              label={`立即评估 (${pendingCount})`}
              size="sm"
              variant="primary"
              isLoading={isBusy}
              isDisabled={isBusy}
              onClick={onEstimatePending}
            />
          )}
        </HStack>
      )}
      {estimatedCount > 0 && failedItems.length === 0 && (
        <Banner
          status="success"
          title={`已统一生成 ${estimatedCount} 项库外共创功能的五岗位工时`}
        />
      )}
      {failedItems.length > 0 && (
        <Banner
          status="error"
          title={`有 ${failedItems.length} 项共创工时评估失败，可单独重试`}
          description={failedItems
            .slice(0, 3)
            .map((item) => `${item.name}：${item.message}`)
            .join('；')}
          endContent={
            isClosed && !isLocked ? (
              <Button
                label="重试失败项"
                size="sm"
                variant="secondary"
                isDisabled={isBusy}
                onClick={onEstimatePending}
              />
            ) : undefined
          }
        />
      )}
      {Boolean(estimationError) && (
        <Banner
          status="error"
          title="批量评估工时失败"
          description={
            estimationError instanceof Error
              ? estimationError.message
              : '请稍后重试'
          }
        />
      )}
    </VStack>
  )
}
