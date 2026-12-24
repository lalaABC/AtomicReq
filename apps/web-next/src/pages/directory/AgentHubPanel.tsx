import { VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { getAiConfig, getAiMcp } from '../../api/governanceAi'
import {
  listAiGuardRules,
  listAiPrompts,
  listAiSkills,
} from '../../api/governanceAiAssets'
import { AgentHubMcpTab } from './AgentHubMcpTab'
import { AgentHubModelsTab } from './AgentHubModelsTab'
import { AgentPipelineWorkspace } from './AgentPipelineWorkspace'
import type { AgentHubFeedback } from './agentHubShared'
import { McpCreateDialog } from './McpCreateDialog'
import { ProviderEditDialog } from './ProviderEditDialog'
import { useAgentHubMcp } from './useAgentHubMcp'
import { useAgentHubModels } from './useAgentHubModels'
import { useAgentHubProviders } from './useAgentHubProviders'

type HubTab = 'pipeline' | 'models' | 'mcp'

export function AgentHubPanel() {
  const [activeTab, setActiveTab] = useState<HubTab>('pipeline')
  const [feedback, setFeedback] = useState<AgentHubFeedback | null>(null)

  // Queries
  const configQuery = useQuery({
    queryKey: ['ai-config'],
    queryFn: getAiConfig,
  })
  const promptsQuery = useQuery({
    queryKey: ['ai-prompts'],
    queryFn: listAiPrompts,
  })
  const skillsQuery = useQuery({
    queryKey: ['ai-skills'],
    queryFn: listAiSkills,
  })
  const mcpQuery = useQuery({
    queryKey: ['ai-mcp'],
    queryFn: getAiMcp,
    retry: false,
  })
  const guardRulesQuery = useQuery({
    queryKey: ['ai-guard-rules'],
    queryFn: listAiGuardRules,
  })

  const models = useAgentHubModels(configQuery, setFeedback)
  const providerEditor = useAgentHubProviders(
    configQuery,
    models.effectiveThinking,
    setFeedback,
  )
  const mcpAdmin = useAgentHubMcp(setFeedback)

  const skillItems = skillsQuery.data?.items ?? []
  const agentCount = configQuery.data?.agentConfigs?.length ?? 0
  const mcpServers = mcpQuery.data?.servers ?? []

  return (
    <VStack gap={3}>
      {feedback && (
        <Banner
          status={feedback.status}
          title={feedback.title}
          description={feedback.description}
          onDismiss={() => setFeedback(null)}
        />
      )}

      <TabList
        value={activeTab}
        onChange={(val) => setActiveTab(val as HubTab)}
        isFullBleed
      >
        <Tab value="pipeline" label={`智能体流水线 (${agentCount})`} />
        <Tab value="models" label={`模型接入 (${models.providers.length})`} />
        <Tab
          value="mcp"
          label={`MCP 服务 (${mcpQuery.data?.servers?.length ?? 0})`}
        />
      </TabList>

      {/* Tab 1: 智能体流水线（系统提示词 + 挂载 Skill + 调用工具与 MCP + 关联规则） */}
      {activeTab === 'pipeline' && (
        <AgentPipelineWorkspace
          config={configQuery.data}
          prompts={promptsQuery.data ?? []}
          skills={skillItems}
          guardRules={guardRulesQuery.data ?? []}
          mcpServers={mcpServers}
          configLoading={configQuery.isLoading}
          configError={
            configQuery.isError
              ? configQuery.error instanceof Error
                ? configQuery.error
                : new Error('配置加载失败')
              : null
          }
          promptsLoading={promptsQuery.isLoading}
          skillsLoading={skillsQuery.isLoading}
          guardRulesLoading={guardRulesQuery.isLoading}
          mcpLoading={mcpQuery.isLoading}
          onFeedback={setFeedback}
        />
      )}

      {/* Tab 2: 模型接入（纯模型供应商 + 全局默认模型 + 决策模型） */}
      {activeTab === 'models' && (
        <AgentHubModelsTab
          configQuery={configQuery}
          models={models}
          providerEditor={providerEditor}
          setFeedback={setFeedback}
        />
      )}

      {/* Tab 3: MCP 工具服务 */}
      {activeTab === 'mcp' && (
        <AgentHubMcpTab
          mcpQuery={mcpQuery}
          mcpAdmin={mcpAdmin}
          mcpServers={mcpServers}
        />
      )}

      {/* 弹窗：编辑 / 新增模型供应商（替代抽屉） */}
      <ProviderEditDialog
        providerEditor={providerEditor}
        apiOptions={models.apiOptions}
      />

      {/* 弹窗：新增 MCP 服务 */}
      <McpCreateDialog mcpAdmin={mcpAdmin} mcpServers={mcpServers} />
    </VStack>
  )
}
