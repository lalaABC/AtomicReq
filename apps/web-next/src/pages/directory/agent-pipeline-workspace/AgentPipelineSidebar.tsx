import {
  Button,
  Card,
  HStack,
  Icon,
  StatusDot,
  Text,
  VStack,
} from '@astryxdesign/core'
import { List, ListItem } from '@astryxdesign/core/List'
import { SparklesIcon } from '@heroicons/react/24/outline'
import type { AiAgentConfigEntry } from '../../../api/governanceAi'
import type { AiPromptItem, AiSkillItem } from '../../../api/governanceAiAssets'
import { type groupPipelineStages, SHARED_NODE_ID } from '../agentHubSkills'
import { styles } from './styles'
import type { useAgentModelConfig } from './useAgentModelConfig'

interface AgentPipelineSidebarProps {
  resolvedNodeId: string
  sharedSkills: AiSkillItem[]
  orderedAgents: AiAgentConfigEntry[]
  stageGroups: ReturnType<typeof groupPipelineStages>
  prompts: AiPromptItem[]
  onSwitchNode: (nodeId: string) => void
  applyRecommendedThinkingMutation: ReturnType<
    typeof useAgentModelConfig
  >['applyRecommendedThinkingMutation']
}

export function AgentPipelineSidebar({
  resolvedNodeId,
  sharedSkills,
  orderedAgents,
  stageGroups,
  prompts,
  onSwitchNode,
  applyRecommendedThinkingMutation,
}: AgentPipelineSidebarProps) {
  return (
    <VStack gap={3}>
      <Card padding={3}>
        <List density="compact">
          <ListItem
            label="00 共用规范"
            description={`${sharedSkills.length} 技能 · 全局词表`}
            isSelected={resolvedNodeId === SHARED_NODE_ID}
            xstyle={[
              resolvedNodeId === SHARED_NODE_ID && styles.navItemSelected,
            ]}
            onClick={() => onSwitchNode(SHARED_NODE_ID)}
          />
        </List>
      </Card>

      <Card padding={3}>
        <VStack gap={2}>
          <HStack hAlign="between" vAlign="center" gap={1}>
            <Text type="supporting" weight="semibold">
              交付流水线（{orderedAgents.length}）
            </Text>
            <Button
              label="推荐省时档"
              size="sm"
              variant="ghost"
              icon={<Icon icon={SparklesIcon} size="sm" />}
              isLoading={applyRecommendedThinkingMutation.isPending}
              onClick={() => applyRecommendedThinkingMutation.mutate()}
            />
          </HStack>

          {stageGroups.map((group) => (
            <VStack key={group.stage} gap={1}>
              <Text type="supporting">{group.stage}</Text>
              <List density="compact">
                {group.items.map((agent) => {
                  const isSelected = resolvedNodeId === agent.id
                  const agentPrompt = agent.promptId
                    ? prompts.find((p) => p.id === agent.promptId)
                    : undefined
                  const stepNo = String(agent.pipelineOrder ?? 0).padStart(
                    2,
                    '0',
                  )
                  return (
                    <ListItem
                      key={agent.id}
                      label={`${stepNo} ${agent.name}`}
                      description={`${agent.effectiveModel || '未选模型'} · ${agent.effectiveThinkingLevel}`}
                      isSelected={isSelected}
                      xstyle={[isSelected && styles.navItemSelected]}
                      endContent={
                        agentPrompt?.draft ? (
                          <HStack
                            gap={1}
                            vAlign="center"
                            style={{ flexWrap: 'nowrap' }}
                          >
                            <StatusDot variant="warning" label="草稿" />
                            <Text type="supporting">草稿</Text>
                          </HStack>
                        ) : undefined
                      }
                      onClick={() => onSwitchNode(agent.id)}
                    />
                  )
                })}
              </List>
            </VStack>
          ))}
        </VStack>
      </Card>
    </VStack>
  )
}
