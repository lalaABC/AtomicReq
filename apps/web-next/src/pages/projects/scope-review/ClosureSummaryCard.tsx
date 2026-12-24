import {
  Badge,
  Button,
  HStack,
  Icon,
  StackItem,
  StatusDot,
  Text,
  VStack,
} from '@astryxdesign/core'
import { SparklesIcon } from '@heroicons/react/24/outline'
import type { ClosureReviewReport } from '../../../api/closureReview'
import { closureVerdictLabel } from './closureSignals'
import { closureStyles } from './styles'

export function ClosureSummaryCard({
  report,
  isClosed,
  isStale,
  pendingEstimateCount,
  totalBlockingCount,
  fixedBlockingCount,
  remainingBlockingCount,
  allBlockingFixed,
  progressPct,
  revisionLocked,
  batchOpen,
  batchCount,
  isSaving,
  isReviewing,
  onOpenBatch,
}: {
  report: ClosureReviewReport
  isClosed: boolean
  isStale: boolean
  pendingEstimateCount: number
  totalBlockingCount: number
  fixedBlockingCount: number
  remainingBlockingCount: number
  allBlockingFixed: boolean
  progressPct: number
  revisionLocked: boolean
  batchOpen: boolean
  batchCount: number
  isSaving: boolean
  isReviewing: boolean
  onOpenBatch: () => void
}) {
  return (
    <VStack gap={2} xstyle={closureStyles.summaryCard}>
      <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
        <HStack gap={2} vAlign="center" wrap="wrap">
          <StatusDot
            variant={
              isClosed && pendingEstimateCount === 0 ? 'success' : 'warning'
            }
            label={closureVerdictLabel(report.verdict)}
          />
          <Text type="body" weight="semibold">
            {isClosed && pendingEstimateCount === 0
              ? '逻辑已闭环且工时已完备，可继续生成原型'
              : isClosed
                ? `逻辑已闭环，待评估 ${pendingEstimateCount} 项共创工时`
                : allBlockingFixed
                  ? `全部 ${totalBlockingCount} 项核心缺口已补齐，可确认复审`
                  : `发现 ${totalBlockingCount} 项核心缺口（剩余 ${remainingBlockingCount} 项待补齐）`}
          </Text>
          {isStale && !allBlockingFixed && (
            <StackItem style={{ flexShrink: 0 }}>
              <Badge variant="info" label="已有修改 · 待复审评估" />
            </StackItem>
          )}
        </HStack>
        {!revisionLocked && !isClosed && batchCount > 0 && !batchOpen && (
          <Button
            label={`按最小范围一键预填（${batchCount} 项）`}
            size="sm"
            variant="secondary"
            icon={<Icon icon={SparklesIcon} size="sm" />}
            isDisabled={isSaving || isReviewing}
            onClick={onOpenBatch}
          />
        )}
      </HStack>

      <Text type="supporting" wordBreak="break-word">
        {report.summary}
      </Text>

      {totalBlockingCount > 0 && (
        <VStack gap={1}>
          <HStack hAlign="between" vAlign="center">
            <Text type="supporting" hasTabularNumbers>
              补齐进度：{fixedBlockingCount} / {totalBlockingCount}
            </Text>
            <Text type="supporting" hasTabularNumbers>
              {progressPct}%
            </Text>
          </HStack>
          <HStack gap={0} xstyle={closureStyles.progressTrack}>
            <StackItem
              size="static"
              xstyle={[
                closureStyles.progressFill,
                allBlockingFixed && closureStyles.progressFillDone,
              ]}
              style={{ width: `${progressPct}%` }}
            />
          </HStack>
        </VStack>
      )}
    </VStack>
  )
}
