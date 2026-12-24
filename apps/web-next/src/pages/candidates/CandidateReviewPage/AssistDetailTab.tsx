import {
  Button,
  Card,
  HStack,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Divider } from '@astryxdesign/core/Divider'
import type { promotionMeta } from './helpers'
import type { ExtendedCandidateItem, ExtendedDraft } from './types'

export function AssistDetailTab({
  activeItem,
  activeDraft,
  activePromotionMeta,
  aiAssistPrompt,
  setAiAssistPrompt,
  aiAssistReply,
  isAiAssistPending,
  onAiAssist,
  aiTweakPrompt,
  setAiTweakPrompt,
  aiTweakReply,
  isAiTweakPending,
  onAiTweak,
}: {
  activeItem: ExtendedCandidateItem
  activeDraft: ExtendedDraft | null
  activePromotionMeta: ReturnType<typeof promotionMeta>
  aiAssistPrompt: string
  setAiAssistPrompt: (val: string) => void
  aiAssistReply: string | null
  isAiAssistPending: boolean
  onAiAssist: () => void
  aiTweakPrompt: string
  setAiTweakPrompt: (val: string) => void
  aiTweakReply: string | null
  isAiTweakPending: boolean
  onAiTweak: () => void
}) {
  return (
    <VStack gap={4}>
      <VStack gap={2}>
        <VStack gap={1}>
          <Text type="body" weight="semibold">
            AI 一句话辅助微调
          </Text>
          <Text type="supporting">一句话描述修改，AI 重新生成草案</Text>
        </VStack>
        <HStack gap={2} vAlign="end" wrap="wrap">
          <StackItem size="fill" style={{ minWidth: '16rem' }}>
            <TextInput
              label="AI 辅助微调指令"
              isLabelHidden
              value={aiAssistPrompt}
              onChange={setAiAssistPrompt}
              placeholder="例如：去掉客户私有接口并重算工时"
            />
          </StackItem>
          <Button
            label="AI 生成优化草案"
            variant="primary"
            size="sm"
            isLoading={isAiAssistPending}
            isDisabled={!aiAssistPrompt.trim()}
            onClick={() => onAiAssist()}
          />
        </HStack>
        {aiAssistReply && (
          <Banner
            status="info"
            title="AI 辅助建议"
            description={aiAssistReply}
          />
        )}
      </VStack>

      <Divider />

      <VStack gap={2}>
        <VStack gap={1}>
          <Text type="body" weight="semibold">
            AI 就地微调并重算 ROI
          </Text>
          <Text type="supporting">
            一句话改复用率、工时或名称，就地更新当前待审项，不新建草案
          </Text>
        </VStack>
        <HStack gap={2} vAlign="end" wrap="wrap">
          <StackItem size="fill" style={{ minWidth: '16rem' }}>
            <TextInput
              label="AI 就地微调指令"
              isLabelHidden
              value={aiTweakPrompt}
              onChange={setAiTweakPrompt}
              placeholder="例如：复用率 70%，工时打八折"
            />
          </StackItem>
          <Button
            label="AI 微调并重算 ROI"
            variant="primary"
            size="sm"
            isLoading={isAiTweakPending}
            isDisabled={!aiTweakPrompt.trim() || !activeItem}
            onClick={() => onAiTweak()}
          />
        </HStack>
        {aiTweakReply && (
          <Banner
            status="info"
            title="AI 微调结果"
            description={aiTweakReply}
          />
        )}
      </VStack>

      <VStack gap={2}>
        <VStack gap={1}>
          <Text type="body" weight="semibold">
            脱敏前来源说明与归类依据
          </Text>
          <Text type="supporting">
            入库去向：{activePromotionMeta.description}
          </Text>
        </VStack>
        <Card variant="muted" padding={3}>
          <VStack gap={1}>
            <Text type="supporting" weight="semibold">
              脱敏前原始需求 / 客户原话
            </Text>
            <Text type="body">
              {activeItem.raw_text ||
                activeItem.statement ||
                '无原始需求文本记录'}
            </Text>
          </VStack>
        </Card>
        {activeDraft?.sanitized_text &&
          activeDraft.sanitized_text !== activeItem.raw_text && (
            <Card variant="muted" padding={3}>
              <VStack gap={1}>
                <Text type="supporting" weight="semibold">
                  AI 脱敏后文本
                </Text>
                <Text type="body">{activeDraft.sanitized_text}</Text>
              </VStack>
            </Card>
          )}
        {activeDraft?.reply && (
          <Text type="supporting">资产成长智能体备注：{activeDraft.reply}</Text>
        )}
      </VStack>
    </VStack>
  )
}
