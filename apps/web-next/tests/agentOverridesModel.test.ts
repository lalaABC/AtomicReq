import assert from 'node:assert/strict'
import test from 'node:test'
import type { AiAgentConfigEntry } from '../src/api/governanceAi.ts'
import {
  buildRecommendedThinkingDrafts,
  FOLLOW_DEFAULT,
  formatThinkingOption,
  resolveEffectiveDraft,
  sourceLabelText,
} from '../src/pages/directory/agentHubSkills.ts'

function entry(overrides: Partial<AiAgentConfigEntry>): AiAgentConfigEntry {
  return {
    id: 'prototype-agent',
    name: '原型规划智能体',
    scope: '规划',
    provider: '',
    model: '',
    thinkingLevel: '',
    effectiveProvider: 'deepseek',
    effectiveModel: 'deepseek-flash',
    effectiveThinkingLevel: 'medium',
    ...overrides,
  }
}

test('resolveEffectiveDraft 正确反映 自身 > 原型规划父级 > 全局默认 继承链', () => {
  const parent = entry({
    id: 'prototype-agent',
    name: '原型规划智能体',
    recommendedThinkingLevel: 'medium',
  })
  const mobile = entry({
    id: 'prototype-mobile-agent',
    name: '移动端原型智能体',
    parentId: 'prototype-agent',
    parentName: '原型规划智能体',
    recommendedThinkingLevel: 'low',
  })
  const admin = entry({
    id: 'prototype-admin-agent',
    name: 'PC 管理后台原型智能体',
    parentId: 'prototype-agent',
    parentName: '原型规划智能体',
    recommendedThinkingLevel: 'low',
  })

  const drafts = {
    'prototype-agent': {
      modelKey: 'magpie::qwen-coder',
      thinkingLevel: 'low',
    },
    'prototype-mobile-agent': {
      modelKey: FOLLOW_DEFAULT,
      thinkingLevel: FOLLOW_DEFAULT,
    },
    'prototype-admin-agent': {
      modelKey: FOLLOW_DEFAULT,
      thinkingLevel: 'off',
    },
  }

  const mobEff = resolveEffectiveDraft(
    mobile,
    drafts,
    'deepseek',
    'deepseek-flash',
    'medium',
  )
  assert.equal(mobEff.model, 'qwen-coder')
  assert.equal(mobEff.modelSource, 'parent')
  assert.equal(mobEff.thinkingLevel, 'low')
  assert.equal(mobEff.thinkingSource, 'parent')
  assert.equal(
    sourceLabelText(mobEff.thinkingSource, mobile.parentName),
    '继承原型规划智能体',
  )

  const admEff = resolveEffectiveDraft(
    admin,
    drafts,
    'deepseek',
    'deepseek-flash',
    'medium',
  )
  assert.equal(admEff.model, 'qwen-coder')
  assert.equal(admEff.thinkingLevel, 'off')
  assert.equal(admEff.thinkingSource, 'self')
  assert.equal(sourceLabelText(admEff.thinkingSource), '独立配置')

  const parentEff = resolveEffectiveDraft(
    parent,
    {
      'prototype-agent': {
        modelKey: FOLLOW_DEFAULT,
        thinkingLevel: FOLLOW_DEFAULT,
      },
    },
    'deepseek',
    'deepseek-flash',
    'medium',
  )
  assert.equal(parentEff.thinkingSource, 'default')
  assert.equal(sourceLabelText(parentEff.thinkingSource), '全局默认')
})

test('buildRecommendedThinkingDrafts 保留自选模型并为写页推荐 low 思考强度', () => {
  const configs: AiAgentConfigEntry[] = [
    entry({
      id: 'prototype-agent',
      recommendedThinkingLevel: 'medium',
      provider: 'magpie',
      model: 'pro-model',
    }),
    entry({
      id: 'prototype-mobile-agent',
      parentId: 'prototype-agent',
      recommendedThinkingLevel: 'low',
    }),
  ]
  const current = {
    'prototype-agent': {
      modelKey: 'magpie::pro-model',
      thinkingLevel: FOLLOW_DEFAULT,
    },
    'prototype-mobile-agent': {
      modelKey: FOLLOW_DEFAULT,
      thinkingLevel: 'high',
    },
  }
  const next = buildRecommendedThinkingDrafts(configs, current, 'medium')
  assert.equal(next['prototype-agent'].modelKey, 'magpie::pro-model')
  assert.equal(next['prototype-agent'].thinkingLevel, FOLLOW_DEFAULT)
  assert.equal(next['prototype-mobile-agent'].thinkingLevel, 'low')
  assert.ok(formatThinkingOption('low').includes('轻量推理'))
})
