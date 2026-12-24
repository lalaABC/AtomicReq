import type { AiProviderEntry } from '../../api/governanceAi'

/** 智能体中心顶部的操作反馈条内容。 */
export type AgentHubFeedback = {
  status: 'success' | 'error'
  title: string
  description?: string
}

export type AgentHubSetFeedback = (feedback: AgentHubFeedback | null) => void

/** 把供应商配置压成后端可接收的纯数据，密钥单独传递。 */
export function serializeProvider(p: AiProviderEntry) {
  return {
    id: p.id,
    name: p.name || p.id,
    baseUrl: p.baseUrl || '',
    api: p.api || 'openai-completions',
    models: p.models.map((m) => ({
      id: m.id,
      name: m.name || m.id,
      contextWindow: m.contextWindow ?? 128000,
      maxTokens: m.maxTokens ?? 16384,
    })),
  }
}
