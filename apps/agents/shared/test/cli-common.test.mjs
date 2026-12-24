/**
 * 契约测试：三个 Agent CLI 共用 cli-common.js 的行为。
 *
 * - readStdin 完整读回 stdin（UTF-8，分块拼接，不丢字符）；
 * - modelFailure 的判定顺序与错误文案（error > length > aborted > 无回复）；
 * - writeJson 输出单行 JSON + 换行；
 * - estimate/growth 的提示词把服务端召回的锚点原样带进模型输入。
 */

import assert from 'node:assert/strict'
import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { PassThrough } from 'node:stream'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import { buildPrompt } from '../../estimate-agent/src/estimate-cli.js'
import {
  buildGrowthPrompt,
  PROMOTION_TYPES,
} from '../../growth-agent/src/growth-cli.js'
import {
  configuredModelExists,
  modelFailure,
  readStdin,
} from '../src/cli-common.js'
import {
  applyGatewayThinkingCompat,
  filterEnabledAgentTools,
  resolveBoundMcpEntries,
  resolveModelRef,
} from '../src/config.js'

function withStdin(chunks) {
  const input = new PassThrough()
  const original = Object.getOwnPropertyDescriptor(process, 'stdin')
  Object.defineProperty(process, 'stdin', { value: input, configurable: true })
  const pending = readStdin()
  for (const chunk of chunks) input.write(chunk)
  input.end()
  return pending.finally(() => {
    if (original) Object.defineProperty(process, 'stdin', original)
  })
}

test('readStdin 按 UTF-8 拼回全部输入，中文与分块都不丢', async () => {
  const text = await withStdin(['{"a":"门店', '报货"}'])
  assert.equal(text, '{"a":"门店报货"}')
})

test('modelFailure 优先报 error，其次 length、aborted，都没有则兜底无回复', () => {
  assert.equal(
    modelFailure({
      messages: [
        { role: 'assistant', stopReason: 'error', errorMessage: '限流' },
      ],
    }),
    '限流',
  )
  assert.equal(
    modelFailure({ messages: [{ role: 'assistant', stopReason: 'error' }] }),
    '模型请求失败',
  )
  assert.equal(
    modelFailure({ messages: [{ role: 'assistant', stopReason: 'length' }] }),
    '模型输出被上限截断',
  )
  assert.equal(
    modelFailure({ messages: [{ role: 'assistant', stopReason: 'aborted' }] }),
    '模型运行被中断',
  )
  assert.equal(
    modelFailure({ messages: [{ role: 'assistant', stopReason: 'stop' }] }),
    null,
  )
  assert.equal(modelFailure({ messages: [] }), '模型没有产生任何回复')
})

test('modelFailure 只看最近一条 assistant，用户消息不干扰', () => {
  const messages = [
    { role: 'assistant', stopReason: 'error', errorMessage: '旧错误' },
    { role: 'user' },
    { role: 'assistant', stopReason: 'stop' },
  ]
  assert.equal(modelFailure({ messages }), null)
})

test('configuredModelExists 对空引用与未知 provider 返回 false', () => {
  assert.equal(configuredModelExists(''), false)
  assert.equal(configuredModelExists('no-such-provider/no-such-model'), false)
})

test('estimate 输入数据把 reference_atoms 原样传入且行为校准留在系统提示词', () => {
  const prompt = buildPrompt({
    project: { code: 'P-1', name: '报货系统' },
    requirement: { name: '库存盘点差异复核', layer: 'backend' },
    reference_atoms: [
      {
        code: 'REQ-INV-001',
        name: '库存盘点',
        module_path: '库存/盘点',
        estimate: { product: 2, design: 0, frontend: 0, backend: 6, test: 2 },
        estimate_total: 10,
      },
    ],
  })
  assert.match(prompt, /REQ-INV-001/)
  assert.match(prompt, /库存\/盘点/)
  assert.match(prompt, /backend:6/)
  assert.match(prompt, /合计：10h/)
  assert.match(prompt, /相似已发布标准功能（reference_atoms）/)

  const sysPrompt = fs.readFileSync(
    path.resolve(
      path.dirname(fileURLToPath(import.meta.url)),
      '../../estimate-agent/prompts/estimate.md',
    ),
    'utf-8',
  )
  assert.ok(sysPrompt.includes('不强制照抄'))
})

test('estimate 没有锚点时不输出 reference_atoms 段', () => {
  const prompt = buildPrompt({
    project: {},
    requirement: { name: 'X' },
    reference_atoms: [],
  })
  assert.doesNotMatch(prompt, /reference_atoms/)
})

test('growth 输入数据把 similar_assets 带进模型输入且禁编编码规则在提示词里', () => {
  const prompt = buildGrowthPrompt({
    raw_text: '门店报货要走三级审批',
    project_id: 'prj_1',
    similar_assets: [
      {
        code: 'REQ-APR-01',
        name: '报货审批',
        module_path: '报货/审批',
        similarity: 66.7,
      },
    ],
  })
  assert.match(prompt, /REQ-APR-01/)
  assert.match(prompt, /报货\/审批/)
  assert.match(prompt, /相似已发布标准功能（similar_assets）/)

  const sysPrompt = fs.readFileSync(
    path.resolve(
      path.dirname(fileURLToPath(import.meta.url)),
      '../../growth-agent/prompts/growth.md',
    ),
    'utf-8',
  )
  assert.ok(sysPrompt.includes('严禁编造标准编码'))
})

test('promotion_type 枚举与 candidate_service.normalize_promotion_type 口径一致', () => {
  assert.deepEqual([...PROMOTION_TYPES].sort(), [
    'business_process',
    'business_rule',
    'customer_private',
    'feature_variant',
    'solution_package',
    'standard_feature',
  ])
})

test('resolveModelRef 支持自带斜杠的模型 ID（含或不含 provider 前缀）', () => {
  const modelsJson = {
    providers: {
      magpie: {
        models: [
          { id: 'auto/glm-5.3-flash' },
          { id: 'google/models/gemini-4-argon' },
        ],
      },
      deepseek: {
        models: [{ id: 'deepseek-flash' }],
      },
    },
  }
  const settings = {
    defaultProvider: 'magpie',
    defaultModel: 'auto/glm-5.3-flash',
  }

  assert.deepEqual(
    resolveModelRef('magpie/auto/glm-5.3-flash', modelsJson, settings),
    {
      providerId: 'magpie',
      modelId: 'auto/glm-5.3-flash',
      ref: 'magpie/auto/glm-5.3-flash',
    },
  )
  assert.deepEqual(
    resolveModelRef('auto/glm-5.3-flash', modelsJson, settings),
    {
      providerId: 'magpie',
      modelId: 'auto/glm-5.3-flash',
      ref: 'magpie/auto/glm-5.3-flash',
    },
  )
  assert.deepEqual(
    resolveModelRef('google/models/gemini-4-argon', modelsJson, settings),
    {
      providerId: 'magpie',
      modelId: 'google/models/gemini-4-argon',
      ref: 'magpie/google/models/gemini-4-argon',
    },
  )
  assert.throws(
    () => resolveModelRef('unknown/not-here', modelsJson, settings),
    /provider unknown 不在共享 AI 配置中/,
  )
})

test('applyGatewayThinkingCompat 仅为自建网关的 GLM/DeepSeek/Qwen 补齐思考协议，不动 OpenAI', () => {
  const glm = applyGatewayThinkingCompat({
    id: 'auto/glm-5.3-flash',
    api: 'openai-completions',
    baseUrl: 'http://127.0.0.1:3425/v1',
  })
  assert.equal(glm.reasoning, true)
  assert.equal(glm.compat?.thinkingFormat, 'zai')

  const ds = applyGatewayThinkingCompat({
    id: 'deepseek-2/deepseek-v4-pro',
    api: 'openai-completions',
    baseUrl: 'http://127.0.0.1:3425/v1',
  })
  assert.equal(ds.reasoning, true)
  assert.equal(ds.compat?.thinkingFormat, 'deepseek')

  const openai = applyGatewayThinkingCompat({
    id: 'gpt-4o',
    api: 'openai-completions',
    baseUrl: 'https://api.openai.com/v1',
  })
  assert.equal(openai.reasoning, undefined)
  assert.equal(openai.compat, undefined)
})

test('filterEnabledAgentTools 按配置启停可选工具，核心必选工具不可停用', () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'atomicreq-tools-'))
  try {
    fs.writeFileSync(
      path.join(tmpDir, 'settings.json'),
      JSON.stringify({
        agentToolOverrides: {
          'requirement-agent': {
            read_project_memories: false,
            submit_requirement_analysis: false,
          },
        },
      }),
    )
    const tools = [
      { name: 'read_project_memories' },
      { name: 'search_standard_assets' },
      { name: 'submit_requirement_analysis' },
    ]
    const filtered = filterEnabledAgentTools('requirement-agent', tools, {
      requiredNames: ['submit_requirement_analysis'],
      aiConfigDir: tmpDir,
    })
    assert.deepEqual(
      filtered.map((t) => t.name),
      ['search_standard_assets', 'submit_requirement_analysis'],
    )
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true })
  }
})

test('resolveBoundMcpEntries 按各智能体绑定与原型家族默认值解析已启用 MCP', () => {
  const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), 'atomicreq-mcp-'))
  try {
    fs.writeFileSync(
      path.join(tmpDir, 'mcp.json'),
      JSON.stringify({
        mcpServers: {
          context7: {
            command: 'npx',
            args: ['-y', '@upstash/context7-mcp'],
            enabled: true,
          },
          disabled_srv: { command: 'npx', args: [], enabled: false },
        },
      }),
    )
    fs.writeFileSync(
      path.join(tmpDir, 'settings.json'),
      JSON.stringify({
        agentMcpBindings: {
          'requirement-agent': { context7: true },
          'prototype-admin-agent': { context7: false },
        },
      }),
    )
    assert.deepEqual(
      resolveBoundMcpEntries('requirement-agent', tmpDir).map((s) => s.name),
      ['context7'],
    )
    assert.deepEqual(
      resolveBoundMcpEntries('prototype-mobile-agent', tmpDir).map(
        (s) => s.name,
      ),
      ['context7'],
    )
    assert.deepEqual(
      resolveBoundMcpEntries('prototype-admin-agent', tmpDir).map(
        (s) => s.name,
      ),
      [],
    )
    assert.deepEqual(
      resolveBoundMcpEntries('estimate-agent', tmpDir).map((s) => s.name),
      [],
    )
  } finally {
    fs.rmSync(tmpDir, { recursive: true, force: true })
  }
})
