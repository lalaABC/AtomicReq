import {
  Card,
  Heading,
  HStack,
  StackItem,
  Tab,
  TabList,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Spinner } from '@astryxdesign/core/Spinner'
import { useMemo, useState } from 'react'
import type { AiConfigResponse, AiMcpServer } from '../../api/governanceAi'
import type {
  AiGuardRuleItem,
  AiPromptItem,
  AiSkillItem,
} from '../../api/governanceAiAssets'
import { AgentGuardRulesSection } from './agent-pipeline-workspace/AgentGuardRulesSection'
import { AgentNodeHeaderCard } from './agent-pipeline-workspace/AgentNodeHeaderCard'
import { AgentPipelineSidebar } from './agent-pipeline-workspace/AgentPipelineSidebar'
import { AgentPromptTab } from './agent-pipeline-workspace/AgentPromptTab'
import { AgentSkillWorkspace } from './agent-pipeline-workspace/AgentSkillWorkspace'
import { AgentToolsTab } from './agent-pipeline-workspace/AgentToolsTab'
import { styles } from './agent-pipeline-workspace/styles'
import type {
  AgentDetailTab,
  SharedDetailTab,
} from './agent-pipeline-workspace/types'
import { useAgentGuardRules } from './agent-pipeline-workspace/useAgentGuardRules'
import { useAgentModelConfig } from './agent-pipeline-workspace/useAgentModelConfig'
import { useAgentPromptWorkspace } from './agent-pipeline-workspace/useAgentPromptWorkspace'
import { useAgentSkillWorkspace } from './agent-pipeline-workspace/useAgentSkillWorkspace'
import {
  groupPipelineStages,
  SHARED_AGENT_ID,
  SHARED_NODE_ID,
  sortPipelineAgents,
} from './agentHubSkills'

export interface AgentPipelineWorkspaceProps {
  config?: AiConfigResponse
  prompts: AiPromptItem[]
  skills: AiSkillItem[]
  guardRules: AiGuardRuleItem[]
  mcpServers?: AiMcpServer[]
  configLoading: boolean
  configError?: Error | null
  promptsLoading: boolean
  skillsLoading: boolean
  guardRulesLoading: boolean
  mcpLoading?: boolean
  onFeedback: (feedback: {
    status: 'success' | 'error'
    title: string
    description?: string
  }) => void
}

export function AgentPipelineWorkspace({
  config,
  prompts,
  skills,
  guardRules,
  mcpServers = [],
  configLoading,
  configError,
  promptsLoading,
  skillsLoading,
  guardRulesLoading,
  mcpLoading = false,
  onFeedback,
}: AgentPipelineWorkspaceProps) {
  const agentConfigs = config?.agentConfigs ?? []
  const providers = config?.providers ?? []
  const defaultProvider = config?.defaults.provider ?? ''
  const defaultModel = config?.defaults.model ?? ''
  const defaultThinking = config?.defaults.thinkingLevel ?? 'medium'
  const thinkingOptions = config?.options?.thinkingLevels ?? [
    'off',
    'minimal',
    'low',
    'medium',
    'high',
  ]

  const orderedAgents = useMemo(
    () => sortPipelineAgents(agentConfigs),
    [agentConfigs],
  )
  const stageGroups = useMemo(
    () => groupPipelineStages(agentConfigs),
    [agentConfigs],
  )

  const [selectedNodeId, setSelectedNodeId] = useState<string>('')
  const resolvedNodeId = useMemo(() => {
    if (selectedNodeId === SHARED_NODE_ID) return SHARED_NODE_ID
    if (
      selectedNodeId &&
      orderedAgents.some((agent) => agent.id === selectedNodeId)
    ) {
      return selectedNodeId
    }
    return orderedAgents[0]?.id ?? SHARED_NODE_ID
  }, [orderedAgents, selectedNodeId])

  const activeAgent = useMemo(
    () => orderedAgents.find((agent) => agent.id === resolvedNodeId) ?? null,
    [orderedAgents, resolvedNodeId],
  )

  const [agentTab, setAgentTab] = useState<AgentDetailTab>('prompt')
  const [sharedTab, setSharedTab] = useState<SharedDetailTab>('skills')

  const {
    setModelKeyDraft,
    setThinkingDraft,
    activeModelDraft,
    activeThinkingDraft,
    isModelDirty,
    resolvedModelChain,
    modelSelectOptions,
    thinkingSelectOptions,
    saveSingleOverrideMutation,
    applyRecommendedThinkingMutation,
    testNodeConnectionMutation,
  } = useAgentModelConfig({
    config,
    agentConfigs,
    providers,
    activeAgent,
    defaultProvider,
    defaultModel,
    defaultThinking,
    thinkingOptions,
    onFeedback,
  })

  const promptWorkspace = useAgentPromptWorkspace({
    activeAgent,
    prompts,
    onFeedback,
  })
  const {
    setSelectedPromptId,
    setPromptError,
    setPromptPreview,
    setPromptHistoryOpen,
    matchedPrompt,
  } = promptWorkspace

  const skillWorkspace = useAgentSkillWorkspace({
    activeAgent,
    skills,
    onFeedback,
  })
  const {
    sharedSkills,
    agentAttributedSkills,
    setSelectedSkillKey,
    setSelectedSkillFile,
    setSkillError,
    setViewingSkillVersion,
    setSkillHistoryOpen,
    setNewSkillOpen,
  } = skillWorkspace

  const { rulesDraft, setRulesDraft, nodeGuardRules, saveGuardRulesMutation } =
    useAgentGuardRules({ resolvedNodeId, guardRules, onFeedback })

  const switchNode = (nodeId: string) => {
    setSelectedNodeId(nodeId)
    setModelKeyDraft(null)
    setThinkingDraft(null)
    setSelectedPromptId('')
    setPromptError(null)
    setPromptPreview(null)
    setPromptHistoryOpen(false)
    setSkillError(null)
    setViewingSkillVersion(null)
    setSkillHistoryOpen(false)
    setNewSkillOpen(false)
    setSelectedSkillKey('')
    setSelectedSkillFile('')
  }

  if (configLoading) {
    return <Spinner label="正在加载智能体流水线…" />
  }

  if (configError) {
    return (
      <Banner
        status="error"
        title="智能体流水线加载失败"
        description={configError.message}
      />
    )
  }

  return (
    <HStack gap={4} xstyle={styles.split}>
      {/* 左侧流水线节点栏 */}
      <StackItem size="static" xstyle={styles.sidebar}>
        <AgentPipelineSidebar
          resolvedNodeId={resolvedNodeId}
          sharedSkills={sharedSkills}
          orderedAgents={orderedAgents}
          stageGroups={stageGroups}
          prompts={prompts}
          onSwitchNode={switchNode}
          applyRecommendedThinkingMutation={applyRecommendedThinkingMutation}
        />
      </StackItem>

      {/* 右侧配置工作区 */}
      <StackItem size="fill" xstyle={styles.detail}>
        {resolvedNodeId === SHARED_NODE_ID || !activeAgent ? (
          <Card padding={4}>
            <VStack gap={3}>
              <Heading level={3}>00 共用规范</Heading>

              <TabList
                value={sharedTab}
                onChange={(val) => setSharedTab(val as SharedDetailTab)}
                hasDivider
              >
                <Tab
                  value="skills"
                  label={`共用 Skill (${sharedSkills.length})`}
                />
                <Tab
                  value="rules"
                  label={`全局规则 (${nodeGuardRules.length})`}
                />
              </TabList>

              {sharedTab === 'skills' ? (
                <AgentSkillWorkspace
                  targetAgentId={SHARED_AGENT_ID}
                  emptyHint="点击右上角可新建共用 Skill。"
                  activeAgent={activeAgent}
                  orderedAgents={orderedAgents}
                  skillsLoading={skillsLoading}
                  workspace={skillWorkspace}
                />
              ) : (
                <AgentGuardRulesSection
                  guardRulesLoading={guardRulesLoading}
                  nodeGuardRules={nodeGuardRules}
                  rulesDraft={rulesDraft}
                  setRulesDraft={setRulesDraft}
                  saveGuardRulesMutation={saveGuardRulesMutation}
                />
              )}
            </VStack>
          </Card>
        ) : (
          <VStack gap={3}>
            {/* 节点顶部：职责定位 + 模型与思考强度单点保存 */}
            <AgentNodeHeaderCard
              activeAgent={activeAgent}
              resolvedModelChain={resolvedModelChain}
              activeModelDraft={activeModelDraft}
              setModelKeyDraft={setModelKeyDraft}
              setThinkingDraft={setThinkingDraft}
              activeThinkingDraft={activeThinkingDraft}
              modelSelectOptions={modelSelectOptions}
              thinkingSelectOptions={thinkingSelectOptions}
              isModelDirty={isModelDirty}
              saveSingleOverrideMutation={saveSingleOverrideMutation}
              testNodeConnectionMutation={testNodeConnectionMutation}
            />

            {/* 节点主体：系统提示词 / 挂载 Skill / 关联规则 一页联动 */}
            <Card padding={4}>
              <VStack gap={3}>
                <TabList
                  value={agentTab}
                  onChange={(val) => setAgentTab(val as AgentDetailTab)}
                  hasDivider
                >
                  <Tab
                    value="prompt"
                    label={
                      matchedPrompt?.draft
                        ? '系统提示词（有草稿）'
                        : '系统提示词'
                    }
                  />
                  <Tab
                    value="skills"
                    label={`挂载 Skill (${agentAttributedSkills.length})`}
                  />
                  <Tab
                    value="tools"
                    label={`调用工具 (${(activeAgent.tools?.length ?? 0) + mcpServers.filter((srv) => srv.enabled && (activeAgent.mcpBindings?.[srv.name] ?? (activeAgent.id === 'prototype-agent' || activeAgent.parentId === 'prototype-agent'))).length})`}
                  />
                  <Tab
                    value="rules"
                    label={`关联规则 (${nodeGuardRules.length})`}
                  />
                </TabList>

                {agentTab === 'prompt' && (
                  <AgentPromptTab
                    activeAgent={activeAgent}
                    prompts={prompts}
                    promptsLoading={promptsLoading}
                    workspace={promptWorkspace}
                  />
                )}

                {agentTab === 'skills' && (
                  <AgentSkillWorkspace
                    targetAgentId={activeAgent.id}
                    emptyHint="点击右上角可新建专属 Skill。"
                    activeAgent={activeAgent}
                    orderedAgents={orderedAgents}
                    skillsLoading={skillsLoading}
                    workspace={skillWorkspace}
                  />
                )}

                {agentTab === 'tools' && (
                  <AgentToolsTab
                    activeAgent={activeAgent}
                    mcpServers={mcpServers}
                    mcpLoading={mcpLoading}
                    saveSingleOverrideMutation={saveSingleOverrideMutation}
                  />
                )}

                {agentTab === 'rules' && (
                  <AgentGuardRulesSection
                    guardRulesLoading={guardRulesLoading}
                    nodeGuardRules={nodeGuardRules}
                    rulesDraft={rulesDraft}
                    setRulesDraft={setRulesDraft}
                    saveGuardRulesMutation={saveGuardRulesMutation}
                  />
                )}
              </VStack>
            </Card>
          </VStack>
        )}
      </StackItem>
    </HStack>
  )
}
