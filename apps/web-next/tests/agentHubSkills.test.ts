import assert from 'node:assert/strict'
import test from 'node:test'
import {
  editorStateJSONToMarkdown,
  markdownToEditorStateJSON,
} from '@astryxdesign/richtext/markdown'
import type { AiAgentConfigEntry } from '../src/api/governanceAi.ts'
import type {
  AiGuardRuleItem,
  AiSkillAgentOption,
  AiSkillItem,
} from '../src/api/governanceAiAssets.ts'
import {
  ALL_AGENTS_VALUE,
  filterGuardRulesForNode,
  filterSkillsByAgent,
  groupPipelineStages,
  resolveAgentPromptIds,
  resolveAgentSkills,
  SHARED_NODE_ID,
  skillAgentName,
  sortPipelineAgents,
} from '../src/pages/directory/agentHubSkills.ts'

const agents: AiSkillAgentOption[] = [
  { id: 'shared', name: '共用技能' },
  { id: 'requirement-agent', name: '需求装配智能体' },
  { id: 'prototype-agent', name: '原型生成智能体' },
]

function skill(id: string, agentId: string): AiSkillItem {
  return {
    id,
    agentId,
    name: id,
    summary: '',
    isSystem: false,
    enabled: true,
    files: [],
  }
}

test('归属名称优先取 agents 里的 name', () => {
  assert.equal(skillAgentName('prototype-agent', agents), '原型生成智能体')
  assert.equal(skillAgentName('shared', agents), '共用技能')
})

test('agents 里找不到时回退 agentId', () => {
  assert.equal(skillAgentName('legacy-agent', agents), 'legacy-agent')
})

test('筛选「全部」返回全部技能', () => {
  const items = [skill('a', 'shared'), skill('b', 'requirement-agent')]
  assert.deepEqual(filterSkillsByAgent(items, ALL_AGENTS_VALUE), items)
})

test('按智能体筛选只保留该智能体名下的技能', () => {
  const items = [skill('a', 'shared'), skill('b', 'requirement-agent')]
  assert.deepEqual(
    filterSkillsByAgent(items, 'requirement-agent').map((item) => item.id),
    ['b'],
  )
})

function agentEntry(
  overrides: Partial<AiAgentConfigEntry>,
): AiAgentConfigEntry {
  return {
    id: 'requirement-agent',
    name: '需求装配智能体',
    scope: '需求',
    provider: '',
    model: '',
    thinkingLevel: '',
    effectiveProvider: 'magpie',
    effectiveModel: 'flash',
    effectiveThinkingLevel: 'medium',
    ...overrides,
  }
}

test('sortPipelineAgents 与 groupPipelineStages 按流水线节点顺序分组', () => {
  const raw = [
    agentEntry({
      id: 'estimate-agent',
      name: '工时估算智能体',
      pipelineOrder: 8,
      pipelineStage: '估算与资产',
    }),
    agentEntry({
      id: 'prototype-mobile-agent',
      name: '移动端原型智能体',
      pipelineOrder: 3,
      pipelineStage: '原型阶段',
    }),
    agentEntry({
      id: 'requirement-agent',
      name: '需求装配智能体',
      pipelineOrder: 1,
      pipelineStage: '需求阶段',
    }),
  ]
  const sorted = sortPipelineAgents(raw)
  assert.deepEqual(
    sorted.map((a) => a.id),
    ['requirement-agent', 'prototype-mobile-agent', 'estimate-agent'],
  )
  const grouped = groupPipelineStages(raw)
  assert.deepEqual(
    grouped.map((g) => g.stage),
    ['需求阶段', '原型阶段', '估算与资产'],
  )
})

test('resolveAgentSkills 按谁用归谁只列出该智能体自身物理目录下的 Skill', () => {
  const mobileAgent = agentEntry({
    id: 'prototype-mobile-agent',
    name: '移动端原型智能体',
    parentId: 'prototype-agent',
    parentName: '原型规划智能体',
  })
  const allSkills: AiSkillItem[] = [
    { ...skill('shared-style', 'shared'), isSystem: false },
    { ...skill('planning-only', 'prototype-agent'), isSystem: false },
    { ...skill('ui-mobile', 'prototype-mobile-agent'), isSystem: false },
    { ...skill('ui-admin', 'prototype-admin-agent'), isSystem: false },
    { ...skill('mobile-gestures', 'prototype-mobile-agent'), isSystem: false },
  ]
  const resolved = resolveAgentSkills(mobileAgent, allSkills)
  assert.deepEqual(
    resolved.map((entry) => `${entry.attribution}:${entry.skill.id}`),
    ['exclusive:ui-mobile', 'exclusive:mobile-gestures'],
  )
})

test('filterGuardRulesForNode 只保留当前节点命中的硬规则前缀', () => {
  const rules: AiGuardRuleItem[] = [
    {
      key: 'requirement.questions',
      group: '需求装配',
      label: '问题数',
      type: 'range',
      description: '',
      value: { min: 2, max: 4 },
      default: { min: 2, max: 4 },
    },
    {
      key: 'prototype.tableRows',
      group: '原型生成',
      label: '行数',
      type: 'range',
      description: '',
      value: { min: 6, max: 8 },
      default: { min: 6, max: 8 },
    },
    {
      key: 'wordlists.fakeData',
      group: '词表',
      label: '禁用演示占位词',
      type: 'list',
      description: '',
      value: ['测试商品'],
      default: ['测试商品'],
    },
    {
      key: 'wordlists.jargon',
      group: '词表',
      label: '技术黑话',
      type: 'list',
      description: '',
      value: ['SQL'],
      default: ['SQL'],
    },
  ]
  assert.deepEqual(
    filterGuardRulesForNode('requirement-agent', rules).map((r) => r.key),
    ['requirement.questions', 'wordlists.fakeData', 'wordlists.jargon'],
  )
  assert.deepEqual(
    filterGuardRulesForNode('prototype-admin-agent', rules).map((r) => r.key),
    ['prototype.tableRows', 'wordlists.fakeData'],
  )
  assert.deepEqual(
    filterGuardRulesForNode(SHARED_NODE_ID, rules).map((r) => r.key),
    ['wordlists.fakeData', 'wordlists.jargon'],
  )
})

test('resolveAgentPromptIds 合并并去重主提示词与同节点附属提示词', () => {
  assert.deepEqual(
    resolveAgentPromptIds(
      agentEntry({
        id: 'growth-agent',
        promptId: 'growth',
        extraPromptIds: ['asset-copilot', 'growth'],
      }),
    ),
    ['growth', 'asset-copilot'],
  )
  assert.deepEqual(resolveAgentPromptIds(undefined), [])
})

test('Lexical Markdown 序列化可往返转换常见提示词结构', () => {
  const md = '# 角色规范\n\n- 严格遵循 `submit_tool` 参数\n- **禁止**编造编号'
  const json = markdownToEditorStateJSON(md)
  assert.ok(json.length > 0)
  const back = editorStateJSONToMarkdown(json)
  assert.match(back, /# 角色规范/)
  assert.match(back, /submit_tool/)
})
