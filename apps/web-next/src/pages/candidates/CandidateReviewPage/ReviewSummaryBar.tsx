import { Button, Card, HStack, Text, Token, VStack } from '@astryxdesign/core'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import type { CandidateReviewAction } from '../../../api/client'
import { REUSE_FACTORS } from './constants'
import type { computeRoi, promotionMeta } from './helpers'
import type {
  ExtendedCandidateItem,
  ExtendedDraft,
  PromotionTypeKey,
} from './types'

export function ReviewSummaryBar({
  activeItem,
  activeDraft,
  activePromotionMeta,
  activePromotionType,
  activeActions,
  reuseFactor,
  roiSummary,
  isPatchPending,
  isRejectPending,
  isAcceptPending,
  openReclassifyDialog,
  onReject,
  onAccept,
  handleReuseFactorSwitch,
}: {
  activeItem: ExtendedCandidateItem
  activeDraft: ExtendedDraft | null
  activePromotionMeta: ReturnType<typeof promotionMeta>
  activePromotionType: PromotionTypeKey
  activeActions: CandidateReviewAction[]
  reuseFactor: number
  roiSummary: ReturnType<typeof computeRoi>
  isPatchPending: boolean
  isRejectPending: boolean
  isAcceptPending: boolean
  openReclassifyDialog: () => void
  onReject: (vars: { id: string; reason?: string }) => void
  onAccept: (item: ExtendedCandidateItem) => void
  handleReuseFactorSwitch: (factor: number) => void
}) {
  return (
    <Card variant="muted" padding={3}>
      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="body" weight="semibold">
              {activeDraft?.name || activeItem.statement || '待人工命名'}
            </Text>
            <Token size="sm" label={activePromotionMeta.label} />
            <Text type="code">
              {activeDraft?.code ||
                `STD-${activeItem.id.slice(-6).toUpperCase()}`}
            </Text>
            <Text type="supporting" hasTabularNumbers>
              置信度 {Math.round(activeItem.confidence * 100)}%
            </Text>
          </HStack>

          <HStack gap={4} vAlign="center" wrap="wrap">
            <Button
              label="改类型 / 归属"
              size="sm"
              variant="secondary"
              onClick={openReclassifyDialog}
            />
            <Button
              label="忽略归档"
              size="sm"
              variant="ghost"
              isLoading={isRejectPending}
              isDisabled={!activeActions.includes('reject')}
              onClick={() =>
                onReject({
                  id: activeItem.id,
                  reason:
                    activePromotionType === 'customer_private'
                      ? '客户私有定制，忽略归档避免污染标准库'
                      : '人工审核忽略归档',
                })
              }
            />
            <Button
              label="批准入库"
              size="sm"
              variant="primary"
              isLoading={isAcceptPending}
              isDisabled={!activeActions.includes('accept')}
              onClick={() => onAccept(activeItem)}
            />
          </HStack>
        </HStack>

        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Text type="supporting">
            落点：{activeItem.module_path || '未分类'}
            {activeDraft?.domain ? ` · ${activeDraft.domain}` : ''}
          </Text>

          <HStack gap={2} vAlign="center" wrap="wrap">
            <HStack gap={1} vAlign="center">
              <Text type="supporting">复用系数</Text>
              {/* 单选取值用 SegmentedControl（官方：2–5 个互斥选项全部可见），不占 primary */}
              <SegmentedControl
                label="复用系数"
                size="sm"
                value={String(reuseFactor)}
                isDisabled={isPatchPending}
                onChange={(value) => handleReuseFactorSwitch(Number(value))}
              >
                {REUSE_FACTORS.map((option) => (
                  <SegmentedControlItem
                    key={option.value}
                    value={String(option.value)}
                    label={option.label}
                  />
                ))}
              </SegmentedControl>
            </HStack>
            <Text type="supporting" weight="semibold" hasTabularNumbers>
              原评 {roiSummary.originalHours.toFixed(1)} h → 复用{' '}
              {roiSummary.reuseHours.toFixed(1)} h · 省{' '}
              {roiSummary.savedHours.toFixed(1)} h（
              {roiSummary.savedDays.toFixed(2)} d，提效{' '}
              {roiSummary.efficiencyPct}%）
            </Text>
          </HStack>
        </HStack>
      </VStack>
    </Card>
  )
}
