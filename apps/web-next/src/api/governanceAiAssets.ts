import { governanceRequest } from './governanceClient'

export interface AiPromptItem extends Record<string, unknown> {
  id: string
  filename: string
  agentName: string
  title: string
  scope: string
  content: string
  charCount: number
  sha256: string
  versionId: string
  publishedAt: string
  draft: string | null
  draftUpdatedAt: string | null
}

export interface AiPromptVersion extends Record<string, unknown> {
  versionId: string
  sha8: string
  savedAt: string
}

export interface AiPromptVersionDetail extends AiPromptVersion {
  content: string
  charCount: number
}

export interface AiPromptVersionDiff extends AiPromptVersion {
  diff: string
}

export interface AiSkillFile extends Record<string, unknown> {
  filename: string
  content: string
  charCount: number
  updatedAt: string
}

export interface AiSkillAgentOption {
  id: string
  name: string
}

export interface AiSkillItem extends Record<string, unknown> {
  id: string
  agentId: string
  name: string
  summary: string
  isSystem: boolean
  isBuiltin: boolean
  enabled: boolean
  files: AiSkillFile[]
}

export async function listAiPrompts(): Promise<AiPromptItem[]> {
  const data = await governanceRequest<{ items: AiPromptItem[] }>('/ai/prompts')
  return data.items ?? []
}

export function saveAiPromptDraft(
  promptId: string,
  content: string,
): Promise<AiPromptItem> {
  return governanceRequest<AiPromptItem>(
    `/ai/prompts/${encodeURIComponent(promptId)}/draft`,
    {
      method: 'PUT',
      body: JSON.stringify({ content }),
    },
  )
}

export function discardAiPromptDraft(promptId: string): Promise<AiPromptItem> {
  return governanceRequest<AiPromptItem>(
    `/ai/prompts/${encodeURIComponent(promptId)}/draft`,
    { method: 'DELETE' },
  )
}

export function publishAiPrompt(
  promptId: string,
  content: string,
): Promise<AiPromptItem> {
  return governanceRequest<AiPromptItem>(
    `/ai/prompts/${encodeURIComponent(promptId)}/publish`,
    {
      method: 'POST',
      body: JSON.stringify({ content }),
    },
  )
}

export async function listAiSkills(): Promise<{
  items: AiSkillItem[]
  agents: AiSkillAgentOption[]
}> {
  const data = await governanceRequest<{
    items: AiSkillItem[]
    agents?: AiSkillAgentOption[]
  }>('/ai/skills')
  return { items: data.items ?? [], agents: data.agents ?? [] }
}

export function saveAiSkill(
  skillId: string,
  payload: {
    agentId?: string
    filename?: string
    content?: string
    enabled?: boolean
  },
): Promise<AiSkillItem> {
  const { agentId, ...rest } = payload
  return governanceRequest<AiSkillItem>(
    `/ai/skills/${encodeURIComponent(skillId)}`,
    {
      method: 'PUT',
      body: JSON.stringify(agentId ? { ...rest, agentId } : rest),
    },
  )
}

export function deleteAiSkill(
  skillId: string,
  agentId: string,
): Promise<{ deleted: string }> {
  return governanceRequest<{ deleted: string }>(
    `/ai/skills/${encodeURIComponent(skillId)}?agentId=${encodeURIComponent(agentId)}`,
    { method: 'DELETE' },
  )
}

export interface AiSkillVersion extends Record<string, unknown> {
  versionId: string
  sha8: string
  savedAt: string
}

export interface AiSkillVersionDetail extends AiSkillVersion {
  files: AiSkillFile[]
}

export async function listAiSkillHistory(
  skillId: string,
  agentId: string,
): Promise<AiSkillVersion[]> {
  const data = await governanceRequest<{ items: AiSkillVersion[] }>(
    `/ai/skills/${encodeURIComponent(skillId)}/history?agentId=${encodeURIComponent(agentId)}`,
  )
  return data.items ?? []
}

export function readAiSkillVersion(
  skillId: string,
  agentId: string,
  versionId: string,
): Promise<AiSkillVersionDetail> {
  return governanceRequest<AiSkillVersionDetail>(
    `/ai/skills/${encodeURIComponent(skillId)}/history/${encodeURIComponent(versionId)}?agentId=${encodeURIComponent(agentId)}`,
  )
}

export function restoreAiSkillVersion(
  skillId: string,
  agentId: string,
  versionId: string,
): Promise<AiSkillItem> {
  return governanceRequest<AiSkillItem>(
    `/ai/skills/${encodeURIComponent(skillId)}/restore/${encodeURIComponent(versionId)}?agentId=${encodeURIComponent(agentId)}`,
    { method: 'POST' },
  )
}

export async function listAiPromptHistory(
  promptId: string,
): Promise<AiPromptVersion[]> {
  const data = await governanceRequest<{ items: AiPromptVersion[] }>(
    `/ai/prompts/${encodeURIComponent(promptId)}/history`,
  )
  return data.items ?? []
}

export function readAiPromptVersion(
  promptId: string,
  versionId: string,
): Promise<AiPromptVersionDetail> {
  return governanceRequest<AiPromptVersionDetail>(
    `/ai/prompts/${encodeURIComponent(promptId)}/history/${encodeURIComponent(versionId)}`,
  )
}

export function diffAiPromptVersion(
  promptId: string,
  versionId: string,
): Promise<AiPromptVersionDiff> {
  return governanceRequest<AiPromptVersionDiff>(
    `/ai/prompts/${encodeURIComponent(promptId)}/diff/${encodeURIComponent(versionId)}`,
  )
}

export function restoreAiPromptVersion(
  promptId: string,
  versionId: string,
): Promise<AiPromptItem> {
  return governanceRequest<AiPromptItem>(
    `/ai/prompts/${encodeURIComponent(promptId)}/restore/${encodeURIComponent(versionId)}`,
    { method: 'POST' },
  )
}

export interface AiGuardRuleItem extends Record<string, unknown> {
  key: string
  group: string
  label: string
  type: 'int' | 'range' | 'list'
  min?: number
  max?: number
  description: string
  value: unknown
  default: unknown
}

export async function listAiGuardRules(): Promise<AiGuardRuleItem[]> {
  const data = await governanceRequest<{ items: AiGuardRuleItem[] }>(
    '/ai/guard-rules',
  )
  return data.items ?? []
}

export async function saveAiGuardRules(
  values: Record<string, unknown>,
): Promise<AiGuardRuleItem[]> {
  const data = await governanceRequest<{ items: AiGuardRuleItem[] }>(
    '/ai/guard-rules',
    { method: 'PUT', body: JSON.stringify({ values }) },
  )
  return data.items ?? []
}
