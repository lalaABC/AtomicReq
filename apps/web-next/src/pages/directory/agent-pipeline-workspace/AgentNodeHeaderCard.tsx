import {
  Button,
  Card,
  Heading,
  HStack,
  StatusDot,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Selector } from '@astryxdesign/core/Selector'
import type { AiAgentConfigEntry } from '../../../api/governanceAi'
import { FOLLOW_DEFAULT, sourceLabelText } from '../agentHubSkills'
import type { useAgentModelConfig } from './useAgentModelConfig'

interface AgentNodeHeaderCardProps {
  activeAgent: AiAgentConfigEntry
  resolvedModelChain: ReturnType<
    typeof useAgentModelConfig
  >['resolvedModelChain']
  activeModelDraft: ReturnType<typeof useAgentModelConfig>['activeModelDraft']
  setModelKeyDraft: ReturnType<typeof useAgentModelConfig>['setModelKeyDraft']
  setThinkingDraft: ReturnType<typeof useAgentModelConfig>['setThinkingDraft']
  activeThinkingDraft: ReturnType<
    typeof useAgentModelConfig
  >['activeThinkingDraft']
  modelSelectOptions: ReturnType<
    typeof useAgentModelConfig
  >['modelSelectOptions']
  thinkingSelectOptions: ReturnType<
    typeof useAgentModelConfig
  >['thinkingSelectOptions']
  isModelDirty: ReturnType<typeof useAgentModelConfig>['isModelDirty']
  saveSingleOverrideMutation: ReturnType<
    typeof useAgentModelConfig
  >['saveSingleOverrideMutation']
  testNodeConnectionMutation: ReturnType<
    typeof useAgentModelConfig
  >['testNodeConnectionMutation']
}

export function AgentNodeHeaderCard({
  activeAgent,
  resolvedModelChain,
  activeModelDraft,
  setModelKeyDraft,
  setThinkingDraft,
  activeThinkingDraft,
  modelSelectOptions,
  thinkingSelectOptions,
  isModelDirty,
  saveSingleOverrideMutation,
  testNodeConnectionMutation,
}: AgentNodeHeaderCardProps) {
  return (
    <Card padding={4}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="start" wrap="wrap" gap={2}>
          <VStack gap={1}>
            <HStack gap={2} vAlign="center" wrap="wrap">
              <Heading level={3}>
                {String(activeAgent.pipelineOrder ?? 0).padStart(2, '0')}{' '}
                {activeAgent.name}
              </Heading>
              {activeAgent.pipelineStage && (
                <Token size="sm" label={activeAgent.pipelineStage} />
              )}
              {activeAgent.parentId && (
                <Token
                  size="sm"
                  label={`继承 ${activeAgent.parentName || '原型规划'}`}
                />
              )}
            </HStack>
            <Text type="supporting">{activeAgent.scope}</Text>
          </VStack>

          {resolvedModelChain && (
            <HStack gap={2} vAlign="center">
              <StatusDot variant="success" label={resolvedModelChain.model} />
              <Text type="supporting">
                {resolvedModelChain.model || '未指定'} ·{' '}
                {resolvedModelChain.thinkingLevel}（
                {sourceLabelText(
                  resolvedModelChain.modelSource,
                  activeAgent.parentName,
                )}
                ）
              </Text>
            </HStack>
          )}
        </HStack>

        <HStack gap={2} vAlign="end" wrap="wrap">
          <Selector
            label="专属模型"
            value={activeModelDraft}
            onChange={setModelKeyDraft}
            options={modelSelectOptions}
          />
          <Selector
            label="思考强度"
            value={activeThinkingDraft}
            onChange={setThinkingDraft}
            options={thinkingSelectOptions}
          />
          <Button
            label="保存节点模型"
            size="sm"
            variant="primary"
            isLoading={saveSingleOverrideMutation.isPending}
            isDisabled={!isModelDirty}
            onClick={() => saveSingleOverrideMutation.mutate(undefined)}
          />
          <Button
            label="测试连通"
            size="sm"
            variant="secondary"
            isLoading={testNodeConnectionMutation.isPending}
            isDisabled={!resolvedModelChain?.model}
            onClick={() => testNodeConnectionMutation.mutate()}
          />
          {activeAgent.recommendedThinkingLevel &&
            resolvedModelChain?.thinkingLevel !==
              activeAgent.recommendedThinkingLevel && (
              <Button
                label={`采用推荐 (${activeAgent.recommendedThinkingLevel})`}
                size="sm"
                variant="ghost"
                onClick={() =>
                  setThinkingDraft(
                    activeAgent.recommendedThinkingLevel ?? FOLLOW_DEFAULT,
                  )
                }
              />
            )}
        </HStack>
      </VStack>
    </Card>
  )
}
