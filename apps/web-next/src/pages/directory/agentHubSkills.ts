import type { AiAgentConfigEntry } from '../../api/governanceAi'
import type {
  AiGuardRuleItem,
  AiSkillAgentOption,
  AiSkillItem,
} from '../../api/governanceAiAssets'

/** 后端约定的共用技能目录标识。 */
export const SHARED_AGENT_ID = 'shared'

/** 流水线左侧栏里代表「全局共用能力」节点的选中 ID。 */
export const SHARED_NODE_ID = SHARED_AGENT_ID

/** 技能列表筛选里代表「不限归属」的取值。 */
export const ALL_AGENTS_VALUE = 'all'

/** 模型/思考强度继承全局或父级时的下拉哨兵值。 */
export const FOLLOW_DEFAULT = '__default__'

const THINKING_DESCRIPTIONS: Record<string, string> = {
  off: 'off · 关闭推理（最快）',
  minimal: 'minimal · 极简推理',
  low: 'low · 轻量推理（写页推荐）',
  medium: 'medium · 均衡推理（规划/审核）',
  high: 'high · 深度推理（较慢）',
}

export function formatThinkingOption(level: string): string {
  return THINKING_DESCRIPTIONS[level] ?? level
}

export interface AgentDraft {
  modelKey: string
  thinkingLevel: string
}

export type ConfigSource = 'self' | 'parent' | 'default'

export function encodeModelKey(provider: string, model: string): string {
  return provider && model ? `${provider}::${model}` : FOLLOW_DEFAULT
}

export function decodeModelKey(key: string): {
  provider: string
  model: string
} {
  if (!key || key === FOLLOW_DEFAULT) return { provider: '', model: '' }
  const idx = key.indexOf('::')
  if (idx < 0) return { provider: '', model: '' }
  return { provider: key.slice(0, idx), model: key.slice(idx + 2) }
}

export function resolveEffectiveDraft(
  item: AiAgentConfigEntry,
  drafts: Record<string, AgentDraft>,
  defaultProvider: string,
  defaultModel: string,
  defaultThinking: string,
): {
  provider: string
  model: string
  thinkingLevel: string
  modelSource: ConfigSource
  thinkingSource: ConfigSource
  parentModel: string
  parentProvider: string
  parentThinking: string
} {
  const own = drafts[item.id]
  const parent = item.parentId ? drafts[item.parentId] : undefined
  const ownModel = decodeModelKey(own?.modelKey ?? FOLLOW_DEFAULT)
  const parentModelDecoded = decodeModelKey(parent?.modelKey ?? FOLLOW_DEFAULT)

  let provider = defaultProvider
  let model = defaultModel
  let modelSource: ConfigSource = 'default'
  if (ownModel.provider && ownModel.model) {
    provider = ownModel.provider
    model = ownModel.model
    modelSource = 'self'
  } else if (parentModelDecoded.provider && parentModelDecoded.model) {
    provider = parentModelDecoded.provider
    model = parentModelDecoded.model
    modelSource = 'parent'
  }

  let thinkingLevel = defaultThinking || 'medium'
  let thinkingSource: ConfigSource = 'default'
  if (own?.thinkingLevel && own.thinkingLevel !== FOLLOW_DEFAULT) {
    thinkingLevel = own.thinkingLevel
    thinkingSource = 'self'
  } else if (parent?.thinkingLevel && parent.thinkingLevel !== FOLLOW_DEFAULT) {
    thinkingLevel = parent.thinkingLevel
    thinkingSource = 'parent'
  }

  return {
    provider,
    model,
    thinkingLevel,
    modelSource,
    thinkingSource,
    parentProvider: parentModelDecoded.provider || defaultProvider,
    parentModel: parentModelDecoded.model || defaultModel,
    parentThinking:
      parent?.thinkingLevel && parent.thinkingLevel !== FOLLOW_DEFAULT
        ? parent.thinkingLevel
        : defaultThinking || 'medium',
  }
}

export function sourceLabelText(
  source: ConfigSource,
  parentName?: string,
): string {
  if (source === 'self') return '独立配置'
  if (source === 'parent') return `继承${parentName || '规划智能体'}`
  return '全局默认'
}

export function buildRecommendedThinkingDrafts(
  agentConfigs: AiAgentConfigEntry[],
  currentDrafts: Record<string, AgentDraft>,
  defaultThinking: string,
): Record<string, AgentDraft> {
  const next: Record<string, AgentDraft> = { ...currentDrafts }
  for (const item of agentConfigs) {
    const cur = next[item.id] ?? {
      modelKey: encodeModelKey(item.provider, item.model),
      thinkingLevel: item.thinkingLevel || FOLLOW_DEFAULT,
    }
    const rec = item.recommendedThinkingLevel
    const nextThinking =
      rec && rec !== (defaultThinking || 'medium') ? rec : FOLLOW_DEFAULT
    next[item.id] = { ...cur, thinkingLevel: nextThinking }
  }
  return next
}

/** 归属智能体的展示名：优先取 agents 里的 name，缺失时回退 agentId。 */
export function skillAgentName(
  agentId: string,
  agents: AiSkillAgentOption[],
): string {
  return agents.find((agent) => agent.id === agentId)?.name ?? agentId
}

/** 按归属筛选技能；ALL_AGENTS_VALUE 表示全部。 */
export function filterSkillsByAgent(
  items: AiSkillItem[],
  agentId: string,
): AiSkillItem[] {
  if (agentId === ALL_AGENTS_VALUE) return items
  return items.filter((item) => item.agentId === agentId)
}

export type SkillAttribution = 'exclusive' | 'shared'

export interface AttributedSkill {
  skill: AiSkillItem
  attribution: SkillAttribution
  attributionLabel: string
}

/** 按后端定义的交付流水线顺序排布专职智能体。 */
export function sortPipelineAgents(
  configs: AiAgentConfigEntry[],
): AiAgentConfigEntry[] {
  return [...configs].sort(
    (a, b) =>
      (a.pipelineOrder ?? 999) - (b.pipelineOrder ?? 999) ||
      a.name.localeCompare(b.name, 'zh-CN'),
  )
}

/** 把已排序的智能体按流水线阶段分组（保留原始阶段出现顺序）。 */
export function groupPipelineStages(
  configs: AiAgentConfigEntry[],
): Array<{ stage: string; items: AiAgentConfigEntry[] }> {
  const sorted = sortPipelineAgents(configs)
  const groups: Array<{ stage: string; items: AiAgentConfigEntry[] }> = []
  for (const item of sorted) {
    const stage = item.pipelineStage?.trim() || '其他能力'
    const existing = groups.find((group) => group.stage === stage)
    if (existing) {
      existing.items.push(item)
    } else {
      groups.push({ stage, items: [item] })
    }
  }
  return groups
}

/** 解析某个智能体在工作台中实际可见并生效的 Skill 列表（谁用归谁：仅显示自身物理目录下的 Skill，不再跨智能体或混入全局共用）。 */
export function resolveAgentSkills(
  agent: AiAgentConfigEntry,
  allSkills: AiSkillItem[],
): AttributedSkill[] {
  return allSkills
    .filter((item) => item.agentId === agent.id)
    .map((skill) => ({
      skill,
      attribution: 'exclusive',
      attributionLabel: '专属',
    }))
}

/** 返回当前智能体关联的所有系统提示词 ID（主提示词 + 同节点附属提示词）。 */
export function resolveAgentPromptIds(
  agent?: Pick<AiAgentConfigEntry, 'promptId' | 'extraPromptIds'> | null,
): string[] {
  if (!agent) return []
  const ids = [agent.promptId, ...(agent.extraPromptIds ?? [])].filter(
    (item): item is string => Boolean(item?.trim()),
  )
  return Array.from(new Set(ids))
}

const AGENT_GUARD_RULE_PREFIXES: Record<string, string[]> = {
  [SHARED_NODE_ID]: ['skills.', 'wordlists.'],
  'requirement-agent': ['requirement.', 'wordlists.'],
  'closure-review-agent': ['closureReview.', 'wordlists.jargon'],
  'requirement-document-agent': ['document.', 'wordlists.jargon'],
  'estimate-agent': ['estimate.'],
  'growth-agent': ['growth.'],
  'prototype-agent': ['prototype.', 'wordlists.fakeData'],
  'prototype-mobile-agent': ['prototype.', 'wordlists.fakeData'],
  'prototype-admin-agent': ['prototype.', 'wordlists.fakeData'],
  'prototype-screen-agent': ['prototype.', 'wordlists.fakeData'],
}

/** 筛选当前选定流水线节点相关的硬规则条目。 */
export function filterGuardRulesForNode(
  nodeId: string,
  rules: AiGuardRuleItem[],
): AiGuardRuleItem[] {
  const prefixes = AGENT_GUARD_RULE_PREFIXES[nodeId]
  if (!prefixes?.length) return []
  return rules.filter((rule) =>
    prefixes.some((prefix) => rule.key.startsWith(prefix)),
  )
}

/** 把硬规则草稿还原为发送给后端的校验键值对；非整数保留原字符串由服务端校验报错。 */
export function parseGuardRuleValue(
  item: AiGuardRuleItem,
  draft: Record<string, string>,
): unknown {
  const toNumber = (text: string) =>
    /^-?\d+$/.test(text.trim()) ? Number(text.trim()) : text
  if (item.type === 'list') {
    const text = draft[item.key] ?? (item.value as string[]).join('\n')
    return text
      .split('\n')
      .map((word) => word.trim())
      .filter(Boolean)
  }
  if (item.type === 'range') {
    const range = item.value as { min: number; max: number }
    return {
      min: toNumber(draft[`${item.key}.min`] ?? String(range.min)),
      max: toNumber(draft[`${item.key}.max`] ?? String(range.max)),
    }
  }
  return toNumber(draft[item.key] ?? String(item.value))
}

/** 从草稿与服务端全量硬规则合成提交载荷（仅覆盖当前变更字段，其余保留当前服务端值）。 */
export function buildGuardRulesPayload(
  allRules: AiGuardRuleItem[],
  draft: Record<string, string>,
): Record<string, unknown> {
  const values: Record<string, unknown> = {}
  for (const item of allRules) {
    values[item.key] = parseGuardRuleValue(item, draft)
  }
  return values
}
