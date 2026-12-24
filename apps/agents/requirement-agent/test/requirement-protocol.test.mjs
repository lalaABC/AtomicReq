/**
 * 契约测试：需求装配 CLI 的双向 NDJSON 工具通道与精简提示词。
 *
 * - 模型发 tool_request → Python 以同 id 的 tool_response 回应；
 * - 单会话最多 8 次只读查询，第 9 次不再发请求；
 * - 初始提示词只带模块计数摘要，不携带全量 L3 资产明细。
 */

import assert from 'node:assert/strict'
import fs from 'node:fs'
import path from 'node:path'
import { PassThrough } from 'node:stream'
import test from 'node:test'
import { fileURLToPath } from 'node:url'
import {
  applyVisibleReply,
  buildPrompt,
  createLineReader,
  createTextGate,
  createToolClient,
  createTurnText,
  MAX_TOOL_ROUNDS,
  normalizeQuestions,
  normalizeRequirementResult,
  READ_ONLY_TOOL_NAMES,
  reconcileVisibleReply,
  resolveRequirementPhase,
} from '../src/requirement-protocol.js'
import { createReadOnlyTools } from '../src/requirement-tools.js'

test('tool_request 带 id 发出，按同 id 的 tool_response 解析结果', async () => {
  const input = new PassThrough()
  const reader = createLineReader(input)
  const emitted = []
  const client = createToolClient({
    reader,
    emit: (record) => emitted.push(record),
  })
  try {
    const pending = client.call('search_standard_assets', { query: '库存盘点' })
    assert.deepEqual(emitted[0], {
      type: 'tool_request',
      id: '1',
      name: 'search_standard_assets',
      args: { query: '库存盘点' },
    })
    input.write(
      JSON.stringify({
        type: 'tool_response',
        id: '1',
        ok: true,
        data: { atoms: [{ code: 'REQ-061' }] },
      }) + '\n',
    )
    const result = await pending
    assert.deepEqual(result, {
      ok: true,
      data: { atoms: [{ code: 'REQ-061' }] },
    })
  } finally {
    reader.close()
  }
})

test('Python 返回失败时工具结果带错误文案而不是抛异常', async () => {
  const input = new PassThrough()
  const reader = createLineReader(input)
  const emitted = []
  const client = createToolClient({
    reader,
    emit: (record) => emitted.push(record),
  })
  try {
    const pending = client.call('get_asset_detail', {
      tier: 'atom',
      code: 'NOPE',
    })
    input.write(
      JSON.stringify({
        type: 'tool_response',
        id: '1',
        ok: false,
        error: '未找到已发布的标准功能 NOPE',
      }) + '\n',
    )
    const result = await pending
    assert.equal(result.ok, false)
    assert.match(result.error, /未找到已发布的标准功能/)
  } finally {
    reader.close()
  }
})

test('第 9 次只读查询被截断，不再发出 tool_request', async () => {
  assert.equal(MAX_TOOL_ROUNDS, 8)
  const input = new PassThrough()
  const reader = createLineReader(input)
  const emitted = []
  const client = createToolClient({
    reader,
    emit: (record) => emitted.push(record),
  })
  try {
    for (let index = 1; index <= MAX_TOOL_ROUNDS; index += 1) {
      const pending = client.call('inspect_project_scope', {})
      input.write(
        JSON.stringify({
          type: 'tool_response',
          id: String(index),
          ok: true,
          data: {},
        }) + '\n',
      )
      assert.equal((await pending).ok, true)
    }
    const rejected = await client.call('inspect_project_scope', {})
    assert.equal(rejected.ok, false)
    assert.match(rejected.error, /最多/)
    assert.equal(emitted.length, MAX_TOOL_ROUNDS)
  } finally {
    reader.close()
  }
})

test('宿主 stdin 关闭时，在途工具请求全部结算为失败', async () => {
  const input = new PassThrough()
  const reader = createLineReader(input)
  const client = createToolClient({
    reader,
    emit: () => {},
  })
  try {
    const first = client.call('search_standard_assets', { query: '库存盘点' })
    const second = client.call('inspect_project_scope', {})
    input.end()
    const results = await Promise.all([first, second])
    assert.deepEqual(results, [
      { ok: false, error: '工具通道已关闭' },
      { ok: false, error: '工具通道已关闭' },
    ])
  } finally {
    reader.close()
  }
})

test('查库前过渡正文不下发；查库后有正文时丢弃暂存，只下发结论段', () => {
  const gate = createTextGate()
  // 模型先吐过渡语
  assert.equal(gate.onText('我先查一下项目范围。'), '')
  assert.equal(gate.onText('稍等。'), '')
  // 发生工具调用：开始放行之后的正文
  gate.onTool()
  // 查库后给出了结论：暂存（过渡语）作废，收尾不再补发
  assert.equal(gate.onText('本轮新增 2 项功能。'), '本轮新增 2 项功能。')
  assert.equal(gate.flush(), '')
})

test('查库后没有正文时，收尾补发工具调用前暂存的唯一正文', () => {
  const gate = createTextGate()
  assert.equal(gate.onText('我先查一下项目范围。'), '')
  gate.onTool()
  // 模型查完库直接提交，没有再说一句话
  assert.equal(gate.flush(), '我先查一下项目范围。')
  assert.equal(gate.flush(), '')
})

test('整轮没有工具调用时，收尾一次性放行暂存正文', () => {
  const gate = createTextGate()
  assert.equal(gate.onText('纯问答：这个项目有三条流程。'), '')
  assert.equal(gate.flush(), '纯问答：这个项目有三条流程。')
  assert.equal(gate.flush(), '')
})

test('工具后只有空白时，空白照常放行但不算正文，收尾仍放行暂存', () => {
  const gate = createTextGate()
  assert.equal(gate.onText('我先查一下项目范围。'), '')
  gate.onTool()
  assert.equal(gate.onText('\n\n'), '\n\n')
  assert.equal(gate.flush(), '我先查一下项目范围。')
  assert.equal(gate.flush(), '')
})

test('一轮正文出口：查库前后都有正文时只下发查库后那段，reply 等于它', () => {
  const emitted = []
  const turn = createTurnText((record) => emitted.push(record))
  turn.onText('我先查一下项目范围。')
  turn.onTool()
  turn.onText('本轮新增 2 项功能。')
  turn.flush()
  const captured = turn.applyReply({ reply: '模型兜底' })
  assert.deepEqual(emitted, [{ type: 'delta', text: '本轮新增 2 项功能。' }])
  assert.equal(turn.visibleText(), '本轮新增 2 项功能。')
  assert.deepEqual(captured, { reply: '本轮新增 2 项功能。' })
})

test('一轮正文出口：查库前有正文、查库后没有时收尾放行查库前那段', () => {
  const emitted = []
  const turn = createTurnText((record) => emitted.push(record))
  turn.onText('这个项目的流程是三条主线。')
  turn.onTool()
  turn.flush()
  const captured = turn.applyReply({ reply: '' })
  assert.deepEqual(emitted, [
    { type: 'delta', text: '这个项目的流程是三条主线。' },
  ])
  assert.deepEqual(captured, { reply: '这个项目的流程是三条主线。' })
})

test('一轮正文出口：整轮无工具时收尾放行；工具后仅空白时放行暂存', () => {
  const plain = []
  const noTool = createTurnText((record) => plain.push(record))
  noTool.onText('纯问答：这个项目有三条流程。')
  noTool.flush()
  assert.deepEqual(plain, [
    { type: 'delta', text: '纯问答：这个项目有三条流程。' },
  ])
  assert.deepEqual(noTool.applyReply({ reply: '兜底' }), {
    reply: '纯问答：这个项目有三条流程。',
  })

  const blanks = []
  const spaced = createTurnText((record) => blanks.push(record))
  spaced.onText('我先查一下。')
  spaced.onTool()
  spaced.onText('\n\n')
  spaced.flush()
  assert.deepEqual(blanks, [
    { type: 'delta', text: '\n\n' },
    { type: 'delta', text: '我先查一下。' },
  ])
})

test('一轮正文出口：没有任何正文时用 reply 兜底补发一次', () => {
  const emitted = []
  const turn = createTurnText((record) => emitted.push(record))
  turn.onTool()
  turn.flush()
  const captured = turn.applyReply({ reply: '已核对，本轮没有新增。' })
  assert.deepEqual(emitted, [{ type: 'delta', text: '已核对，本轮没有新增。' }])
  assert.deepEqual(captured, { reply: '已核对，本轮没有新增。' })
})

test('可见正文优先覆盖 reply；没有正文时补发一次兜底正文', () => {
  assert.deepEqual(reconcileVisibleReply('已查到 2 项', '兜底'), {
    reply: '已查到 2 项',
    emitText: null,
  })
  assert.deepEqual(reconcileVisibleReply('', '兜底正文'), {
    reply: '兜底正文',
    emitText: '兜底正文',
  })
  assert.deepEqual(reconcileVisibleReply('   ', ''), {
    reply: null,
    emitText: null,
  })
})

test('兜底接线：无正文时补发 delta 并覆盖 reply，有正文时原样保留且不发 delta', () => {
  const emitted = []
  const captured = { reply: '兜底正文', questions: [] }

  const replaced = applyVisibleReply('', captured, (record) =>
    emitted.push(record),
  )
  assert.deepEqual(emitted, [{ type: 'delta', text: '兜底正文' }])
  assert.deepEqual(replaced, { reply: '兜底正文', questions: [] })
  assert.notEqual(replaced, captured)

  emitted.length = 0
  const kept = applyVisibleReply('已查到 2 项', captured, (record) =>
    emitted.push(record),
  )
  assert.deepEqual(emitted, [])
  assert.deepEqual(kept, { reply: '已查到 2 项', questions: [] })

  // 两边都为空的极端情况：原样返回，不改写也不补发。
  const untouched = { reply: '' }
  assert.equal(
    applyVisibleReply('', untouched, (record) => emitted.push(record)),
    untouched,
  )
  assert.deepEqual(emitted, [])
})

test('只读工具注册名单与协议常量一致', () => {
  const toolClient = { call: async () => ({ ok: true, data: {} }) }
  const tools = createReadOnlyTools(toolClient)
  assert.deepEqual(
    tools.map((tool) => tool.name),
    [...READ_ONLY_TOOL_NAMES],
  )
  assert.equal(new Set(READ_ONLY_TOOL_NAMES).size, 5)
})

test('初始提示词不下发全量资产与需求，只给模块计数与流程节点', () => {
  const atoms = Array.from({ length: 61 }, (_, index) => ({
    code: `REQ-BULK-${String(index).padStart(3, '0')}`,
    name: index === 60 ? '冷库温控巡检' : `批量标准功能${index}`,
  }))
  const requirements = Array.from({ length: 45 }, (_, index) => ({
    code: `R-INCR-${index}`,
    name: `增量需求名${index}`,
  }))
  const prompt = buildPrompt({
    project: { code: 'P-1', name: '冷库项目', endpoints: ['PC Web 管理后台'] },
    assembly_mode: 'increment',
    atoms,
    requirements,
    catalog: {
      solutions: [
        { code: 'SOL-COLD', name: '冷库方案', industry_name: '冷链' },
      ],
    },
    module_scope: [{ module: '用户中心', count: 5 }],
    flows: [
      {
        title: '报货审批',
        status: 'draft',
        steps: ['门店提交', '店长审核', '仓库发货'],
      },
    ],
    history: [],
    message: '再加一个库存盘点',
  })
  assert.match(prompt, /increment（增量）/)
  assert.match(prompt, /SOL-COLD 冷库方案/)
  assert.match(prompt, /用户中心：5 项/)
  assert.match(prompt, /报货审批［draft］：门店提交 → 店长审核 → 仓库发货/)
  assert.match(prompt, /本次客户原话\/补充：再加一个库存盘点/)
  assert.doesNotMatch(prompt, /REQ-BULK-060/)
  assert.doesNotMatch(prompt, /冷库温控巡检/)
  for (const requirement of requirements) {
    assert.doesNotMatch(prompt, new RegExp(requirement.code))
    assert.doesNotMatch(prompt, new RegExp(requirement.name))
  }

  // 行为流程准则由配置中心系统提示词掌控，不再写死在用户消息构造里
  const sysPrompt = fs.readFileSync(
    path.resolve(
      path.dirname(fileURLToPath(import.meta.url)),
      '../prompts/requirement.md',
    ),
    'utf-8',
  )
  const queryAt = sysPrompt.indexOf('先查后写')
  const replyAt = sysPrompt.indexOf('自然语言回复')
  const submitAt = sysPrompt.indexOf('submit_requirement_analysis')
  assert.ok(sysPrompt.includes('inspect_project_scope'))
  assert.ok(sysPrompt.includes('查完前勿输出任何文字'))
  assert.ok(sysPrompt.includes('仅写一段'))
  assert.ok(queryAt >= 0 && queryAt < replyAt && replyAt < submitAt)
})

test('requirement-agent 协议能正确解析 phase: clarify 与结构化 questions，且空 features 不报错', () => {
  const result = normalizeRequirementResult({
    phase: 'clarify',
    reply: '先确认 2 个关键口径再为您出完整方案。',
    questions: [
      {
        question: '线上收款是平台统一收款，还是多商户分账？',
        why: '直接影响清结算模块选型与定制工时',
        required: true,
        options: [
          {
            label: '平台统一收款',
            value: '所有门店收款先进入总部平台账户，月底统一对账',
            impact: '标准复用',
          },
          {
            label: '多商户自动分账',
            value: '按订单实时拆分给各门店或供应商账户',
            impact: '+16h 定制',
          },
        ],
      },
      {
        question: '下单后是总部集中发货，还是附近门店履约？',
        why: '决定库存归属与拆单逻辑',
        required: false,
        options: [
          {
            label: '总部集中发货',
            value: '由总仓统一出库发货',
            impact: '标准复用',
          },
          {
            label: '  ',
            value: '  ',
          },
        ],
      },
    ],
    system_features: [],
  })

  assert.equal(result.phase, 'clarify')
  assert.deepEqual(result.system_features, [])
  assert.deepEqual(result.matched_solution_codes, [])
  assert.deepEqual(result.matched_module_codes, [])
  assert.deepEqual(result.intents, [])
  assert.deepEqual(result.flows, [])
  assert.equal(result.questions.length, 2)
  assert.deepEqual(result.questions[0], {
    question: '线上收款是平台统一收款，还是多商户分账？',
    why: '直接影响清结算模块选型与定制工时',
    required: true,
    options: [
      {
        label: '平台统一收款',
        value: '所有门店收款先进入总部平台账户，月底统一对账',
        impact: '标准复用',
      },
      {
        label: '多商户自动分账',
        value: '按订单实时拆分给各门店或供应商账户',
        impact: '+16h 定制',
      },
    ],
  })
  assert.equal(result.questions[1].required, false)
  assert.equal(result.questions[1].options.length, 1)
})

test('未显式返回 phase 时按清单与必答问题自动判定 clarify 或 assemble，并兼容旧字符串问题（按传入上限截断）', () => {
  const legacyQuestions = normalizeQuestions(
    [
      '是否需要多门店独立库存？',
      '   ',
      '是否需要多门店独立库存？',
      { question: '是否接入微信支付？', why: '涉及商户号资质' },
      '是否需要发票管理？',
      '是否需要会员积分？',
      '第 5 条应被截断',
    ],
    { maxQuestions: 4, maxOptions: 4 },
  )
  assert.equal(legacyQuestions.length, 4)
  assert.deepEqual(legacyQuestions[0], {
    question: '是否需要多门店独立库存？',
    why: '',
    required: true,
    options: [],
  })
  assert.equal(legacyQuestions[1].question, '是否接入微信支付？')
  assert.equal(legacyQuestions[1].why, '涉及商户号资质')
  assert.equal(legacyQuestions[1].required, true)

  assert.equal(resolveRequirementPhase({}, legacyQuestions), 'clarify')
  assert.equal(
    resolveRequirementPhase(
      { system_features: [{ module_l1: '订单', name: '下单' }] },
      legacyQuestions,
    ),
    'assemble',
  )
  assert.equal(
    resolveRequirementPhase(
      { matched_solution_codes: ['SOL-1'] },
      legacyQuestions,
    ),
    'assemble',
  )
  assert.equal(
    resolveRequirementPhase(
      { matched_module_codes: ['MOD-1'] },
      legacyQuestions,
    ),
    'assemble',
  )
  assert.equal(
    resolveRequirementPhase(
      { intents: [{ action: 'create', object: '订单' }] },
      legacyQuestions,
    ),
    'assemble',
  )
  assert.equal(
    resolveRequirementPhase({}, [
      { question: '可选问题', why: '', required: false, options: [] },
    ]),
    'assemble',
  )
})

test('requirement.md 声明 phase 与结构化 questions 规范且不手写 prompt_version', () => {
  const promptPath = path.resolve(
    path.dirname(fileURLToPath(import.meta.url)),
    '..',
    'prompts',
    'requirement.md',
  )
  const content = fs.readFileSync(promptPath, 'utf8')
  assert.match(content, /"clarify"/)
  assert.match(content, /"assemble"/)
  assert.match(content, /requirement-clarification/)
  assert.match(content, /options/)
  assert.ok(
    !/^prompt_version\s*:/m.test(content),
    '不得手写 prompt_version 字段',
  )
})

test('read_project_memories 注册为只读工具且 schema 只有白名单参数', () => {
  const tools = createReadOnlyTools(
    { call: async () => ({ ok: true, data: {} }) },
    { onTool: () => {} },
  )
  const tool = tools.find((item) => item.name === 'read_project_memories')
  assert.ok(tool, 'read_project_memories 必须注册')
  assert.equal(tool.label, '查阅项目记忆')
  const keys = Object.keys(tool.parameters.properties ?? {})
  assert.deepEqual([...keys].sort(), [
    'categories',
    'ids',
    'limit',
    'query',
    'scope_keys',
  ])
})

test('normalizeRequirementResult 保留 memory_proposals 且最多 8 条', () => {
  const proposals = Array.from({ length: 10 }, (_item, index) => ({
    category: 'decision',
    title: `口径 ${index}`,
    content: `口径 ${index} 的完整内容`,
  }))
  proposals.push('脏数据')
  const result = normalizeRequirementResult({ memory_proposals: proposals })
  assert.equal(result.memory_proposals.length, 8)
  assert.ok(result.memory_proposals.every((item) => typeof item === 'object'))
  assert.deepEqual(
    normalizeRequirementResult({}).memory_proposals,
    [],
    '缺字段时必须是空数组',
  )
})

test('buildPrompt 注入 L0 红线全文与 L1 记忆索引', () => {
  const prompt = buildPrompt({
    project: { code: 'P-1', name: '记忆项目' },
    message: '继续聊',
    memory_catalog: {
      l0_pinned: {
        profile: { id: 'pmem_p', content: '项目名称：记忆项目' },
        exclusions: [
          {
            id: 'pmem_e1',
            title: '不做：小程序分享',
            content: '本期明确不做「微信小程序分享」。',
          },
        ],
        waivers: [
          {
            id: 'pmem_w1',
            title: '豁免：结算周期',
            content: '客户已确认接受月结 60 天。',
          },
        ],
      },
      l1_directory: [
        { id: 'pmem_e1', category: 'exclusion', title: '不做：小程序分享' },
        { id: 'pmem_d1', category: 'decision', title: '对账按自然月' },
      ],
      stats: { total_active: 2 },
    },
  })
  assert.match(prompt, /项目范围红线|范围红线（本期明确不做）/)
  assert.match(prompt, /本期明确不做「微信小程序分享」/)
  assert.match(prompt, /客户已确认接受月结 60 天/)
  assert.match(prompt, /pmem_d1 对账按自然月/)
  assert.match(prompt, /read_project_memories/)
})

test('buildPrompt 无记忆目录时不输出记忆段', () => {
  const prompt = buildPrompt({
    project: { code: 'P-2', name: '无记忆项目' },
    message: '开聊',
  })
  assert.doesNotMatch(prompt, /项目记忆目录/)
})

test('结构化问题保留 kind，普通问题不凭空多出 kind 字段', () => {
  const questions = normalizeQuestions(
    [
      {
        question: '本期要覆盖哪些使用端？',
        why: '决定端上工时',
        required: true,
        kind: 'endpoints',
      },
      {
        question: '后端用什么技术栈？',
        why: '决定技术方案',
        required: true,
        kind: 'tech_stack',
      },
      {
        question: '普通问题需要选项？',
        why: '演示默认 kind',
        required: true,
        kind: 'single',
        options: [
          { label: '需要', value: '需要处理' },
          { label: '不需要', value: '本期不做' },
        ],
      },
    ],
    { maxQuestions: 4, maxOptions: 4 },
  )
  assert.equal(questions[0].kind, 'endpoints')
  assert.deepEqual(questions[0].options, [])
  assert.equal(questions[1].kind, 'tech_stack')
  assert.equal('kind' in questions[2], false)
})

test('结构化题卡的扩展字段按 kind 透传（unit/columns/rows/fields）', () => {
  const questions = normalizeQuestions(
    [
      {
        question: '日均订单量什么量级？',
        why: '影响调度选型',
        kind: 'number',
        unit: '单/天',
      },
      {
        question: '温区怎么划分？',
        why: '影响库位与波次',
        kind: 'table',
        columns: ['温区', '温度范围', '典型货品'],
        rows: [
          ['冷藏', '0~4℃', '果蔬'],
          ['冷冻', '-18℃', '冻肉'],
        ],
      },
      {
        question: '项目信息确认一下',
        why: '写回项目属性',
        kind: 'fields',
        fields: [
          { label: '项目名称', value: '冷链平台' },
          { label: '所属行业', value: '生鲜冷链与供应链' },
        ],
      },
      { question: '普通问题不应带扩展字段', why: '演示', unit: '人' },
    ],
    { maxQuestions: 4, maxOptions: 4 },
  )
  assert.equal(questions[0].unit, '单/天')
  assert.deepEqual(questions[1].columns, ['温区', '温度范围', '典型货品'])
  assert.deepEqual(questions[1].rows, [
    ['冷藏', '0~4℃', '果蔬'],
    ['冷冻', '-18℃', '冻肉'],
  ])
  assert.deepEqual(questions[2].fields, [
    { label: '项目名称', value: '冷链平台' },
    { label: '所属行业', value: '生鲜冷链与供应链' },
  ])
  assert.equal('unit' in questions[3], false)
  assert.equal('columns' in questions[3], false)
})
