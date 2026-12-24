/**
 * 方案闭环审核 CLI 的可复现集成测试。
 *
 * 每个用例启动本机 127.0.0.1 的 OpenAI 兼容 stub，走真实的
 * CLI 子进程 → Pi SDK → HTTP/SSE → 工具回传链路；不访问真实模型、不使用客户数据。
 */

import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  buildRequirementLookup,
  buildReviewPrompt,
  normalizeScope,
  TOOL_NAME,
  validateReviewData,
} from '../src/closure-review-cli.js'
import {
  hasToolResult,
  runCli,
  startStub,
  textChunks,
  toolCallChunks,
  writeAiConfig,
} from './fixtures/closure-review-stub.mjs'

const SCOPE = {
  schema: 'atomicreq.closure_review.v1',
  project: {
    id: 'P-CLOSURE-1',
    code: 'P-CLOSURE-1',
    name: '采购协同',
    endpoints: ['admin'],
    tech_stack: [],
  },
  requirements: [
    {
      id: 'REQ-1',
      code: 'R1',
      name: '采购申请提交',
      module: '采购',
      role: '采购员',
      terminal: 'admin',
      description: '采购员提交采购申请，部门经理审批。',
      acceptance: ['审批通过后生成采购单'],
    },
    {
      id: 'REQ-2',
      code: 'R2',
      name: '采购结果通知',
      module: '通知',
      role: '系统',
      description: '审批完成后通知申请人。',
      acceptance: ['申请人收到通知'],
    },
  ],
  business_rules: [],
  business_processes: [],
  confirmation_questions: [],
}

function scopeWith(marker) {
  return {
    ...SCOPE,
    project: { ...SCOPE.project, name: marker },
    requirements: [
      {
        ...SCOPE.requirements[0],
        id: `REQ-${marker}`,
        name: `${marker}提交`,
        description: `${marker}提交后进入审批。`,
      },
    ],
  }
}

async function withStub(t, handler) {
  const stub = await startStub(handler)
  t.after(() => stub.close())
  const config = writeAiConfig({ baseUrl: stub.baseUrl })
  t.after(() => fs.rmSync(config.dir, { recursive: true, force: true }))
  return { stub, config }
}

test('闭环：真实 SDK 只暴露 submit_closure_review，返回实际模型与 closed', async (t) => {
  const { stub, config } = await withStub(t, ({ body }) =>
    hasToolResult(body)
      ? { chunks: textChunks('审核完成。') }
      : {
          chunks: toolCallChunks(TOOL_NAME, {
            verdict: 'closed',
            summary: '采购申请从提交、审批到结果通知已形成闭环。',
            issues: [],
          }),
        },
  )

  const result = await runCli({
    input: { scope: SCOPE },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.ok(result.json, `stdout 不是 JSON：${result.stdout}\n${result.stderr}`)
  assert.deepEqual(result.json, {
    ok: true,
    model: 'stub/stub-model',
    data: {
      verdict: 'closed',
      summary: '采购申请从提交、审批到结果通知已形成闭环。',
      issues: [],
    },
  })

  assert.equal(
    stub.requests.length,
    1,
    '提交即收敛：工具调用捕获后立即结束会话，不再发起收尾请求',
  )
  const first = stub.requests[0]
  assert.equal(first.url, '/v1/chat/completions')
  assert.equal(
    first.headers.authorization,
    'Bearer test-key',
    '应从 .env 加载共享密钥',
  )
  assert.equal(first.body.model, 'stub-model')
  assert.deepEqual(
    first.body.tools.map((tool) => tool.function.name),
    [TOOL_NAME],
    '模型只能看到唯一一个审核工具',
  )

  const messageText = (message) => {
    if (typeof message.content === 'string') return message.content
    if (Array.isArray(message.content)) {
      return message.content
        .map((block) => (typeof block === 'string' ? block : block?.text || ''))
        .join('\n')
    }
    return ''
  }
  const system = first.body.messages.find(
    (message) => message.role === 'system',
  )
  assert.ok(
    messageText(system).includes('被审数据'),
    '系统提示词必须声明数据边界',
  )
  assert.ok(
    messageText(system).includes('closure-gap-remediation'),
    '系统提示词必须注入已启用的 closure-gap-remediation Skill',
  )
  assert.ok(messageText(system).includes(TOOL_NAME))
  const userText = first.body.messages.map(messageText).join('\n')
  assert.match(userText, /REQ-1/)
  assert.match(userText, /REQ-2/)
  assert.ok(userText.includes('<scope_data>'))
  for (const name of ['read', 'bash', 'edit', 'write']) {
    assert.ok(
      !first.body.tools.some((tool) => tool.function.name === name),
      `不得向模型暴露内置工具 ${name}`,
    )
  }
  // 提交即收敛：捕获结论后立即结束会话，不再把工具结果回传给模型续写。
  assert.equal(stub.requests.length, 1, '提交后不应再发起续写请求')
})

test('显式 model：按共享配置中的 provider/model 真实选择', async (t) => {
  const { config } = await withStub(t, ({ body }) =>
    hasToolResult(body)
      ? { chunks: textChunks('审核完成。') }
      : {
          chunks: toolCallChunks(TOOL_NAME, {
            verdict: 'closed',
            summary: '显式模型审核完成。',
            issues: [],
          }),
        },
  )
  const result = await runCli({
    input: { scope: SCOPE, model: 'stub/stub-model' },
    configDir: config.dir,
  })
  assert.equal(result.json?.ok, true, result.stdout + result.stderr)
  assert.equal(result.json.model, 'stub/stub-model')
})

test('输出错：工具参数不合法时返回安全失败', async (t) => {
  const { config } = await withStub(t, (_request, index) => {
    if (index >= 2) return { chunks: textChunks('结束。') }
    return {
      chunks: toolCallChunks(TOOL_NAME, {
        verdict: 'closed',
        summary: '结构错误的结论',
        issues: 'not-an-array',
      }),
    }
  })
  const result = await runCli({
    input: { scope: SCOPE },
    configDir: config.dir,
    timeoutMs: 20000,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.equal(result.json?.ok, false)
  assert.match(result.json.error, /工具|issues|未调用|审核/)
})

test('缺证：gaps 保留跨模块的真实 requirement_ids 与清洗后的 suggested_answers', async (t) => {
  const { config } = await withStub(t, ({ body }) =>
    hasToolResult(body)
      ? { chunks: textChunks('审核完成。') }
      : {
          chunks: toolCallChunks(TOOL_NAME, {
            verdict: 'gaps',
            summary: '主流程能串起来，但审批驳回后的退回与通知链路未说明。',
            issues: [
              {
                title: '审批驳回后的处理未说明',
                dimension: '异常与退回',
                severity: 'clarify',
                requirement_ids: ['REQ-1', 'REQ-2'],
                evidence:
                  'REQ-1 只描述了审批通过后生成采购单；REQ-2 只描述了审批完成后通知申请人，未说明驳回或撤回时如何处理。',
                suggestion:
                  '请确认审批驳回或撤回后是否通知申请人、是否允许修改后重新提交，以及此时流程停在哪个节点。',
                suggested_answers: [
                  '  审批驳回后退回采购员修改原申请并支持重新提交，同时站内通知驳回原因。  ',
                  '审批驳回后直接终止申请并站内通知申请人，需重办时重新提交新申请。',
                  '   ',
                  '审批驳回后退回采购员修改原申请并支持重新提交，同时站内通知驳回原因。',
                ],
              },
            ],
          }),
        },
  )

  const result = await runCli({
    input: { scope: SCOPE },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.ok(result.json, result.stdout)
  assert.equal(result.json.ok, true)
  assert.equal(result.json.data.verdict, 'gaps')
  assert.deepEqual(result.json.data.issues[0].requirement_ids, [
    'REQ-1',
    'REQ-2',
  ])
  assert.deepEqual(result.json.data.issues[0].suggested_answers, [
    '审批驳回后退回采购员修改原申请并支持重新提交，同时站内通知驳回原因。',
    '审批驳回后直接终止申请并站内通知申请人，需重办时重新提交新申请。',
  ])
  assert.match(result.json.data.issues[0].evidence, /REQ-1/)
})

test('缺证：insufficient 不会被当成 closed', async (t) => {
  const { config } = await withStub(t, ({ body }) =>
    hasToolResult(body)
      ? { chunks: textChunks('审核完成。') }
      : {
          chunks: toolCallChunks(TOOL_NAME, {
            verdict: 'insufficient',
            summary: '当前信息不足以判断数据看板是否闭环。',
            issues: [
              {
                title: '看板需求信息不足',
                dimension: '前置数据与规则',
                severity: 'clarify',
                requirement_ids: ['REQ-9'],
                evidence:
                  '需求 REQ-9 仅提供名称「数据看板」，未说明查询对象、指标口径、筛选条件和可见范围。',
                suggestion:
                  '请补充看板服务的角色、核心指标与口径、筛选维度，以及哪些角色可以查看哪些数据。',
                suggested_answers: [
                  '看板只给总部运营看，指标为各门店订货额与履约率，按区域筛选。',
                  '看板给总部与区域经理看，按门店筛选，指标口径与经营报表一致。',
                ],
              },
            ],
          }),
        },
  )

  const result = await runCli({
    input: {
      scope: {
        ...SCOPE,
        requirements: [{ id: 'REQ-9', name: '数据看板' }],
      },
    },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.equal(result.json?.ok, true)
  assert.equal(result.json.data.verdict, 'insufficient')
  assert.deepEqual(result.json.data.issues[0].requirement_ids, ['REQ-9'])
})

test('伪造引用：无效需求 id 被剔除，问题降级为项目级而不整份拒绝', async (t) => {
  const { config } = await withStub(t, ({ body }) =>
    hasToolResult(body)
      ? { chunks: textChunks('审核完成。') }
      : {
          chunks: toolCallChunks(TOOL_NAME, {
            verdict: 'gaps',
            summary: '存在缺口。',
            issues: [
              {
                title: '伪造引用',
                dimension: '异常与退回',
                severity: 'blocker',
                requirement_ids: ['REQ-404'],
                evidence: '模型声称的需求 REQ-404 并不在输入中。',
                suggestion: '请补充真实需求。',
                suggested_answers: [
                  '由店长在门店端发起退款，财务复核通过后原路退回。',
                  '由客服代客发起退款，店长确认后财务复核打款。',
                ],
              },
            ],
          }),
        },
  )

  const result = await runCli({
    input: { scope: SCOPE },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  // 2.0 容错：无效引用被剔除，该问题降级为项目级问题，不再整份拒绝。
  assert.equal(result.json?.ok, true)
  assert.equal(result.json.data.verdict, 'gaps')
  assert.equal(result.json.data.issues.length, 1)
  assert.deepEqual(result.json.data.issues[0].requirement_ids, [])
  assert.match(result.json.data.issues[0].fingerprint, /^[0-9a-f]{12}$/)
  assert.equal(result.json.model, 'stub/stub-model')
})

test('无模型工具调用：返回安全失败而不是空审核', async (t) => {
  const { stub, config } = await withStub(t, () => ({
    chunks: textChunks('我已经在正文里完成审核，但没有调用工具。'),
  }))

  const result = await runCli({
    input: { scope: SCOPE },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.equal(result.json?.ok, false)
  assert.match(result.json.error, /未调用/)
  assert.match(result.json.error, new RegExp(TOOL_NAME))
  assert.equal(result.json.model, 'stub/stub-model')
  // 2.0 容错：首轮未调工具时同一会话补发 1 次纠偏，二次仍失败才返回错误。
  assert.equal(stub.requests.length, 2, '纠偏只补发一次，不无限重试')
})

test('provider 错误：返回中文安全错误且不回传密钥', async (t) => {
  const { config } = await withStub(t, () => ({
    httpError: {
      status: 401,
      body: {
        error: {
          message: 'invalid api key sk-live-should-not-leak',
          type: 'authentication_error',
        },
      },
    },
  }))

  const result = await runCli({
    input: { scope: SCOPE },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.equal(result.json?.ok, false)
  assert.match(result.json.error, /凭据/)
  assert.equal(result.json.model, 'stub/stub-model')
  const lowered = result.stdout.toLowerCase()
  assert.ok(!lowered.includes('sk-live'), result.stdout)
  assert.ok(!lowered.includes('invalid api key'), result.stdout)
  assert.ok(!lowered.includes('traceback'), result.stdout)
})

test('超时：内部超时中止模型并返回中文错误', async (t) => {
  const { config } = await withStub(t, () => ({ hang: true }))
  const result = await runCli({
    input: { scope: SCOPE },
    configDir: config.dir,
    env: { CLOSURE_REVIEW_TIMEOUT_MS: '600' },
    timeoutMs: 15000,
  })
  assert.equal(
    result.code,
    0,
    `CLI 未在超时后退出：${result.stdout}\n${result.stderr}`,
  )
  assert.equal(result.json?.ok, false)
  assert.match(result.json.error, /超时/)
  assert.equal(result.json.model, 'stub/stub-model')
})

test('并发：两个 CLI 进程各自拿到自己的审核结果', async (t) => {
  const { stub, config } = await withStub(t, ({ body }) => {
    if (hasToolResult(body)) return { chunks: textChunks('审核完成。') }
    const raw = JSON.stringify(body.messages || [])
    const marker = raw.includes('并发甲')
      ? '并发甲'
      : raw.includes('并发乙')
        ? '并发乙'
        : '未知'
    return {
      chunks: toolCallChunks(TOOL_NAME, {
        verdict: 'closed',
        summary: `${marker} 的采购流程已闭环。`,
        issues: [],
      }),
    }
  })

  const [first, second] = await Promise.all([
    runCli({ input: { scope: scopeWith('并发甲') }, configDir: config.dir }),
    runCli({ input: { scope: scopeWith('并发乙') }, configDir: config.dir }),
  ])
  assert.equal(first.json?.ok, true, first.stdout + first.stderr)
  assert.equal(second.json?.ok, true, second.stdout + second.stderr)
  assert.match(first.json.data.summary, /并发甲/)
  assert.match(second.json.data.summary, /并发乙/)
  assert.ok(!first.json.data.summary.includes('并发乙'))
  assert.ok(!second.json.data.summary.includes('并发甲'))
  assert.equal(first.json.model, 'stub/stub-model')
  assert.equal(second.json.model, 'stub/stub-model')
  // 提交即收敛：两个进程各自只发一次请求（不再有工具结果后的收尾请求）。
  assert.equal(stub.requests.length, 2)
})

test('需求字段截断：不能据此误报 closed', async (t) => {
  const { config } = await withStub(t, ({ body }) =>
    hasToolResult(body)
      ? { chunks: textChunks('审核完成。') }
      : {
          chunks: toolCallChunks(TOOL_NAME, {
            verdict: 'closed',
            summary: '忽略截断标记，直接判闭环。',
            issues: [],
          }),
        },
  )
  const result = await runCli({
    input: {
      scope: {
        ...SCOPE,
        requirements: [
          { id: 'REQ-LONG', name: '超长需求', description: '长'.repeat(9000) },
        ],
      },
    },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.equal(result.json?.ok, false)
  assert.match(result.json.error, /截断/)
  assert.match(result.json.error, /closed/)
})

test('仅项目流程或确认问题被截断时，closed 仍被拒绝', async (t) => {
  const { config } = await withStub(t, ({ body }) =>
    hasToolResult(body)
      ? { chunks: textChunks('审核完成。') }
      : {
          chunks: toolCallChunks(TOOL_NAME, {
            verdict: 'closed',
            summary: '忽略截断标记，直接判闭环。',
            issues: [],
          }),
        },
  )
  const cases = [
    {
      name: '项目流程',
      scope: {
        ...SCOPE,
        business_processes: [
          { id: 'FL-1', name: '采购审批流程', description: '流'.repeat(9000) },
        ],
      },
    },
    {
      name: '确认问题',
      scope: {
        ...SCOPE,
        confirmation_questions: [
          {
            question: '审批驳回后如何处理？',
            answer: '答'.repeat(9000),
            required: true,
            status: 'confirmed',
          },
        ],
      },
    },
  ]
  for (const item of cases) {
    const result = await runCli({
      input: { scope: item.scope },
      configDir: config.dir,
    })
    assert.equal(result.code, 0, result.stderr)
    assert.equal(
      result.json?.ok,
      false,
      `${item.name} 应拒绝 closed：${result.stdout}`,
    )
    assert.match(result.json.error, /截断/, item.name)
    assert.match(result.json.error, /closed/, item.name)
  }
})

test('消息体过长：模型调用前拒绝，不静默丢需求', async (t) => {
  const { stub, config } = await withStub(t, () => ({
    chunks: toolCallChunks(TOOL_NAME, {
      verdict: 'closed',
      summary: '不应被调用',
      issues: [],
    }),
  }))
  const requirements = Array.from({ length: 100 }, (_, index) => ({
    id: `REQ-BIG-${index}`,
    name: `大批量需求 ${index}`,
    description: '长'.repeat(1200),
  }))
  const result = await runCli({
    input: { scope: { ...SCOPE, requirements } },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.equal(result.json?.ok, false)
  assert.match(result.json.error, /过大/)
  assert.match(result.json.error, /上限/)
  assert.match(result.json.error, /不是模型服务临时故障/)
  assert.match(result.json.error, /分批/)
  assert.equal(result.json.model, 'stub/stub-model')
  assert.equal(stub.requests.length, 0, '超长输入不得进入模型')
})

test('输出契约：closed 携带 blocker 时终判校正为 gaps，gaps 只有 suggestion 时归一化 closed', () => {
  const known = ['REQ-1']
  const closedWithBlocker = validateReviewData(
    {
      verdict: 'closed',
      summary: '已闭环',
      issues: [
        {
          title: '仍缺审批',
          dimension: '发起与角色',
          severity: 'blocker',
          requirement_ids: ['REQ-1'],
          evidence: '未说明审批人。',
          suggestion: '补充审批人。',
        },
      ],
    },
    known,
  )
  // 2.0 不再整份拒绝：终判对齐为 gaps，summary 同步替换为缺口口径。
  assert.equal(closedWithBlocker.ok, true, closedWithBlocker.error)
  assert.equal(closedWithBlocker.data.verdict, 'gaps')
  assert.match(closedWithBlocker.data.summary, /缺口/)
  assert.equal(closedWithBlocker.data.issues[0].severity, 'blocker')

  const gapsOnlySuggestion = validateReviewData(
    {
      verdict: 'gaps',
      summary: '有缺口',
      issues: [
        {
          title: '可以加个导出',
          dimension: '通知与下一节点',
          severity: 'suggestion',
          requirement_ids: ['REQ-1'],
          evidence: '未提供导出。',
          suggestion: '按需增加导出。',
        },
      ],
    },
    known,
  )
  // 无阻断问题时 gaps 归一化为 closed，summary 同步替换为闭环口径。
  assert.equal(gapsOnlySuggestion.ok, true, gapsOnlySuggestion.error)
  assert.equal(gapsOnlySuggestion.data.verdict, 'closed')
  assert.match(gapsOnlySuggestion.data.summary, /闭环/)

  const closedWithSuggestion = validateReviewData(
    {
      verdict: 'closed',
      summary: '已闭环',
      issues: [
        {
          title: '可选增加导出',
          dimension: '通知与下一节点',
          severity: 'suggestion',
          requirement_ids: ['REQ-1'],
          evidence: '输入未提供导出，但当前闭环不依赖它。',
          suggestion: '后续可按需增加。',
        },
      ],
    },
    known,
  )
  assert.equal(closedWithSuggestion.ok, true, closedWithSuggestion.error)

  const projectLevelIssue = validateReviewData(
    {
      verdict: 'gaps',
      summary: '项目级缺口',
      issues: [
        {
          title: '项目缺少统一通知策略',
          dimension: '通知与下一节点',
          severity: 'clarify',
          requirement_ids: [],
          evidence: '快照未提供项目级通知策略。',
          suggestion: '请确认通知渠道和责任人。',
        },
      ],
    },
    known,
  )
  assert.equal(projectLevelIssue.ok, true, projectLevelIssue.error)
})

test('输出契约：必答问题未确认时 closed 被校正为 gaps', () => {
  const result = validateReviewData(
    { verdict: 'closed', summary: '已闭环', issues: [] },
    ['REQ-1'],
    {
      scope: {
        confirmation_questions: [{ required: true, status: 'open' }],
      },
    },
  )
  assert.equal(result.ok, true, result.error)
  assert.equal(result.data.verdict, 'gaps')
})

test('输出契约：服务端确定性硬伤参与阻断，closed + 必答问题校正为 gaps', () => {
  const withKnown = validateReviewData(
    { verdict: 'closed', summary: '已闭环', issues: [] },
    ['REQ-1'],
    {
      scope: {
        confirmation_questions: [{ required: true, status: 'open' }],
      },
      knownIssueCount: 1,
    },
  )
  assert.equal(withKnown.ok, true, withKnown.error)
  // 必答问题未确认时即使有确定性硬伤兜底也不能 closed。
  assert.equal(withKnown.data.verdict, 'gaps')

  const hardOnly = validateReviewData(
    { verdict: 'closed', summary: '已闭环', issues: [] },
    ['REQ-1'],
    { knownIssueCount: 1 },
  )
  // 服务端已有确定性硬伤时，模型谎报 closed 同样被校正为 gaps。
  assert.equal(hardOnly.ok, true, hardOnly.error)
  assert.equal(hardOnly.data.verdict, 'gaps')
})

test('输出契约：有服务端确定性硬伤时，非 closed 允许模型不重复罗列', () => {
  const withKnown = validateReviewData(
    { verdict: 'gaps', summary: '仍有缺口', issues: [] },
    ['REQ-1'],
    { knownIssueCount: 1 },
  )
  assert.equal(withKnown.ok, true, withKnown.error)
  assert.equal(withKnown.data.verdict, 'gaps')

  // 无已知硬伤时模型报 gaps 却给不出任何问题：无阻断即归一化为 closed。
  const withoutKnown = validateReviewData(
    { verdict: 'gaps', summary: '仍有缺口', issues: [] },
    ['REQ-1'],
    { knownIssueCount: 0 },
  )
  assert.equal(withoutKnown.ok, true, withoutKnown.error)
  assert.equal(withoutKnown.data.verdict, 'closed')
})

test('输入校验：需求 id 重复或缺失在模型调用前失败', () => {
  assert.throws(
    () =>
      normalizeScope({
        requirements: [
          { id: 'REQ-1', name: '甲' },
          { id: 'REQ-1', name: '乙' },
        ],
      }),
    /需求 id 重复/,
  )
  assert.throws(
    () => normalizeScope({ requirements: [{ name: '没有 id' }] }),
    /缺少有效 id/,
  )
})

test('输出契约：suggested_answers 默认空数组，并做去空、去重、单条 140 字裁剪与最多 4 条上限', () => {
  const overlong = '超'.repeat(160)
  const result = validateReviewData(
    {
      verdict: 'gaps',
      summary: '存在待确认口径。',
      issues: [
        {
          title: '未提供 suggested_answers',
          dimension: '异常与退回',
          severity: 'clarify',
          requirement_ids: ['REQ-1'],
          evidence: 'REQ-1 未说明撤回规则。',
          suggestion: '补充撤回规则。',
        },
        {
          title: '需要清洗 suggested_answers',
          dimension: '前置数据与规则',
          severity: 'clarify',
          requirement_ids: ['REQ-1'],
          evidence: 'REQ-1 未说明结算周期。',
          suggestion: '补充结算周期。',
          suggested_answers: [
            '',
            '   ',
            123,
            `  ${overlong}  `,
            overlong,
            '按自然月月底统一对账结算。',
            '每笔订单验收通过后 T+3 自动结算。',
            '季度末统一开票结算。',
            '第 5 条应被截断。',
          ],
        },
      ],
    },
    ['REQ-1'],
  )
  assert.equal(result.ok, true, result.error)
  assert.deepEqual(result.data.issues[0].suggested_answers, [])
  assert.equal(result.data.issues[1].suggested_answers.length, 4)
  assert.equal(result.data.issues[1].suggested_answers[0], '超'.repeat(140))
  assert.deepEqual(result.data.issues[1].suggested_answers.slice(1), [
    '按自然月月底统一对账结算。',
    '每笔订单验收通过后 T+3 自动结算。',
    '季度末统一开票结算。',
  ])
})

test('2.0 复审模式：执行器只传轮次、上轮问题、变更需求与豁免指纹', () => {
  const prompt = buildReviewPrompt('{"requirements":[]}', 1, false, [], {
    round: 2,
    mode: 'recheck',
    previous_issues: [
      { fingerprint: 'fp-1', title: '缺财务复核', requirement_ids: ['REQ-1'] },
    ],
    changed_requirement_ids: ['REQ-2'],
    waived_fingerprints: ['fp-9'],
  })
  assert.match(prompt, /第 2 轮（复审）/)
  assert.match(prompt, /复审上下文：/)
  assert.match(prompt, /缺财务复核/)
  assert.match(prompt, /REQ-2/)
  assert.match(prompt, /fp-9/)
})

test('2.0 初审模式：执行器不含复审上下文，且收敛纪律在系统提示词中声明', () => {
  const prompt = buildReviewPrompt('{"requirements":[]}', 1, false, [], {
    round: 1,
    mode: 'initial',
  })
  assert.match(prompt, /第 1 轮（初审）/)
  assert.doesNotMatch(prompt, /复审上下文：/)

  const sysPrompt = fs.readFileSync(
    path.resolve(
      path.dirname(fileURLToPath(import.meta.url)),
      '../prompts/closure-review.md',
    ),
    'utf-8',
  )
  assert.ok(sysPrompt.includes('最多报 6 条'))
  assert.ok(sysPrompt.includes('复审（第 2 轮起）'))
  assert.ok(sysPrompt.includes('严禁对未改老需求发散新问题'))
})

test('2.0 ID 智能映射：模型用编码或名称也能解析为真实 id', () => {
  const lookup = buildRequirementLookup([
    { id: 'pre_a1', code: 'REQ-001', name: '订单退款' },
    { id: 'pre_b2', code: 'REQ-002', name: '库存盘点' },
  ])
  const result = validateReviewData(
    {
      verdict: 'gaps',
      summary: '有缺口',
      issues: [
        {
          title: '交接断档',
          dimension: '异常与退回',
          severity: 'clarify',
          requirement_ids: ['REQ-001', '库存盘点', '完全不存在', 42],
          evidence: '未说明。',
          suggestion: '补充口径。',
        },
      ],
    },
    lookup,
  )
  assert.equal(result.ok, true, result.error)
  // 编码与名称都映射回真实 id；无效项剔除，剩余保留。
  assert.deepEqual(result.data.issues[0].requirement_ids, ['pre_a1', 'pre_b2'])
  assert.equal(result.data.issues[0].fingerprint.length, 12)
})

test('2.0 纠偏成功：首轮未调工具，纠偏后模型提交结论', async (t) => {
  let requestCount = 0
  const { config } = await withStub(t, ({ body }) => {
    requestCount += 1
    if (hasToolResult(body)) {
      return { chunks: textChunks('审核完成。') }
    }
    if (requestCount === 1) {
      return { chunks: textChunks('我先读一下快照……') }
    }
    return {
      chunks: toolCallChunks(TOOL_NAME, {
        verdict: 'closed',
        summary: '纠偏后提交的闭环结论。',
        issues: [],
      }),
    }
  })

  const result = await runCli({
    input: { scope: SCOPE },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.equal(result.json?.ok, true, JSON.stringify(result.json))
  assert.equal(result.json.data.verdict, 'closed')
  assert.match(result.json.data.summary, /纠偏后/)
})

test('2.0 verdict 自洽对齐：复审第 3 轮 clarify 降级且闭环；豁免指纹过滤由服务端完成', () => {
  const known = ['REQ-1']
  // 第 3 轮：模型只报一条 clarify → 降级 suggestion 后终判 closed。
  const round3 = validateReviewData(
    {
      verdict: 'gaps',
      summary: '还有一个澄清项',
      issues: [
        {
          title: '通知对象待确认',
          dimension: '通知与下一节点',
          severity: 'clarify',
          requirement_ids: ['REQ-1'],
          evidence: '未说明。',
          suggestion: '确认通知对象。',
        },
      ],
    },
    known,
    { round: 3 },
  )
  assert.equal(round3.ok, true, round3.error)
  assert.equal(round3.data.verdict, 'closed')
  assert.equal(round3.data.issues[0].severity, 'suggestion')

  // 第 1 轮同样的 clarify 仍然阻断（维持 gaps）。
  const round1 = validateReviewData(
    {
      verdict: 'gaps',
      summary: '还有一个澄清项',
      issues: [
        {
          title: '通知对象待确认',
          dimension: '通知与下一节点',
          severity: 'clarify',
          requirement_ids: ['REQ-1'],
          evidence: '未说明。',
          suggestion: '确认通知对象。',
        },
      ],
    },
    known,
    { round: 1 },
  )
  assert.equal(round1.ok, true, round1.error)
  assert.equal(round1.data.verdict, 'gaps')
})

test('首轮模型报错（402）不再补发纠偏请求，只请求一次', async (t) => {
  const { stub, config } = await withStub(t, () => ({
    httpError: {
      status: 402,
      body: {
        error: {
          message: 'insufficient balance',
          type: 'insufficient_quota',
        },
      },
    },
  }))

  const result = await runCli({
    input: { scope: SCOPE },
    configDir: config.dir,
  })
  assert.equal(result.code, 0, result.stderr)
  assert.equal(result.json?.ok, false)
  assert.match(result.json.error, /余额不足/)
  // 首轮已确认模型故障时不得再白调第二次 LLM。
  assert.equal(stub.requests.length, 1, '首轮报错后不应有纠偏请求')
})

test('复审提示词透传已拍板决策指纹 resolved_fingerprints', async () => {
  const { buildReviewPrompt } = await import('../src/closure-review-scope.js')
  const prompt = buildReviewPrompt('{}', 1, false, [], {
    round: 2,
    mode: 'recheck',
    previous_issues: [],
    changed_requirement_ids: [],
    waived_fingerprints: ['waive0000001'],
    resolved_fingerprints: ['24d605c6dd30'],
  })
  assert.match(prompt, /人工已拍板结案指纹/)
  assert.match(prompt, /24d605c6dd30/)
})

test('审核提示词按需附加本次临时要求，空白时不添加冗余区块', async () => {
  const { buildReviewPrompt } = await import('../src/closure-review-scope.js')
  const withoutExtra = buildReviewPrompt('{}', 1, false, [], {}, '   ')
  assert.equal(withoutExtra.includes('本次人工附加审核要求'), false)

  const withExtra = buildReviewPrompt(
    '{}',
    1,
    false,
    [],
    {},
    '重点检查财务对账与退款退回分支',
  )
  assert.match(withExtra, /本次人工附加审核要求/)
  assert.match(withExtra, /重点检查财务对账与退款退回分支/)
})
