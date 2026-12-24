import { governanceRequest } from './governanceClient'

export interface AiModelEntry {
  id: string
  name: string
  contextWindow?: number
  maxTokens?: number
}

export interface AiProviderEntry extends Record<string, unknown> {
  id: string
  name: string
  baseUrl?: string
  api?: string
  apiKeyVar?: string
  apiKey?: { configured: boolean; hint: string }
  models: AiModelEntry[]
}

export interface AiAgentToolInfo {
  name: string
  label: string
  kind: string
  description: string
  required?: boolean
  enabled?: boolean
}

export interface AiAgentConfigEntry extends Record<string, unknown> {
  id: string
  name: string
  scope: string
  parentId?: string
  parentName?: string
  pipelineOrder?: number
  pipelineStage?: string
  promptId?: string
  extraPromptIds?: string[]
  promptAnchors?: string[]
  tools?: AiAgentToolInfo[]
  mcpBindings?: Record<string, boolean>
  recommendedThinkingLevel?: string
  provider: string
  model: string
  thinkingLevel: string
  effectiveProvider: string
  effectiveModel: string
  effectiveThinkingLevel: string
  modelSource?: 'self' | 'parent' | 'default'
  thinkingSource?: 'self' | 'parent' | 'default'
}

export interface AiDecisionModelConfig {
  enabled: boolean
  protocol?: string
  providerId: string
  baseUrl: string
  model: string
  apiKeyVar?: string
  apiKey?: { configured: boolean; hint: string }
  effectiveBaseUrl?: string
  effectiveApiKeyConfigured?: boolean
}

export interface AiConfigResponse {
  providers: AiProviderEntry[]
  defaults: {
    provider: string
    model: string
    thinkingLevel: string
  }
  agentConfigs?: AiAgentConfigEntry[]
  decisionModel?: AiDecisionModelConfig
  paths?: {
    models?: string
    settings?: string
    env?: string
  }
  options?: {
    thinkingLevels?: string[]
    apis?: string[]
  }
}

export interface AiMcpServer extends Record<string, unknown> {
  name: string
  transport: string
  command: string
  args: string[]
  url: string
  headers: Record<string, string>
  exposure: string
  enabled: boolean
}

export interface AiMcpResponse {
  servers: AiMcpServer[]
  count: number
  options?: { exposures?: string[] }
  path?: string
}

export interface RemoteModelsResponse {
  models: Array<{ id: string; name?: string }>
}

export function getAiConfig(): Promise<AiConfigResponse> {
  return governanceRequest<AiConfigResponse>('/ai/config')
}

export function saveAiConfig(
  payload: Record<string, unknown>,
): Promise<AiConfigResponse> {
  return governanceRequest<AiConfigResponse>('/ai/config', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function saveAgentOverride(
  agentId: string,
  payload: {
    provider?: string
    model?: string
    thinkingLevel?: string
    toolOverrides?: Record<string, boolean>
    mcpBindings?: Record<string, boolean>
  },
): Promise<AiConfigResponse> {
  return governanceRequest<AiConfigResponse>(
    `/ai/agents/${encodeURIComponent(agentId)}`,
    {
      method: 'PUT',
      body: JSON.stringify(payload),
    },
  )
}

export function getAiModels(): Promise<RemoteModelsResponse> {
  return governanceRequest<RemoteModelsResponse>('/ai/models')
}

export function probeAiModels(payload: {
  providerId: string
  baseUrl: string
  apiKey?: string
}): Promise<RemoteModelsResponse> {
  return governanceRequest<RemoteModelsResponse>('/ai/models', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function getAiMcp(): Promise<AiMcpResponse> {
  return governanceRequest<AiMcpResponse>('/ai/mcp')
}

export function saveAiMcp(payload: {
  servers: AiMcpServer[]
}): Promise<AiMcpResponse> {
  return governanceRequest<AiMcpResponse>('/ai/mcp', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export interface AiConnectionTestResponse {
  ok: boolean
  model: string
  thinkingLevel: string
  latencyMs: number
  firstTokenMs?: number | null
  thinkingChars: number
  replyPreview?: string
  error?: string
}

export function testAiConnection(payload: {
  providerId?: string
  modelId?: string
  thinkingLevel?: string
}): Promise<AiConnectionTestResponse> {
  return governanceRequest<AiConnectionTestResponse>('/ai/test', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function clearAiApiKey(providerId: string): Promise<AiConfigResponse> {
  return governanceRequest<AiConfigResponse>(
    `/ai/config/api-key/${encodeURIComponent(providerId)}`,
    { method: 'DELETE' },
  )
}

export interface AiDecisionTestResponse {
  ok: boolean
  protocol: string
  model: string
  endpoint: string
  latencyMs: number
  sampleProbability?: number | null
  error?: string
}

export function testAiDecisionConnection(payload: {
  enabled?: boolean
  providerId?: string
  baseUrl?: string
  model?: string
  apiKey?: string
}): Promise<AiDecisionTestResponse> {
  return governanceRequest<AiDecisionTestResponse>('/ai/decision/test', {
    method: 'POST',
    body: JSON.stringify(payload),
  })
}

export function clearAiDecisionApiKey(): Promise<AiConfigResponse> {
  return governanceRequest<AiConfigResponse>('/ai/config/decision-api-key', {
    method: 'DELETE',
  })
}
