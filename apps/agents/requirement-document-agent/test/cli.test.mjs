import assert from 'node:assert/strict'
import test from 'node:test'
import {
  buildDocumentPrompt,
  generateDocument,
  validatePayload,
} from '../src/cli.js'

function payload() {
  return {
    audience: 'customer',
    project: { name: '资料管理', code: 'P-01' },
    sectionOutline: [
      { id: 'intro', title: '1 引言' },
      { id: 'overview', title: '2 总体描述' },
      { id: 'roles', title: '3 角色与对象' },
      { id: 'scope', title: '4 功能需求' },
      { id: 'quality', title: '5 非功能需求' },
      { id: 'interfaces', title: '6 数据与接口' },
      { id: 'acceptance', title: '7 验收标准' },
      { id: 'tracking', title: '8 需求追踪' },
      { id: 'excluded', title: '9 分期实施' },
      { id: 'appendix', title: '附录' },
    ],
    ids: { fr: ['FR-01-01'], ac: ['AC-01'], nfr: [], tbd: [] },
    requirements: [
      {
        code: 'FR-01-01',
        name: '查询资料',
        group: '资料',
        strength: '必须',
        acceptance_ids: ['AC-01'],
      },
    ],
    acceptance: [{ code: 'AC-01', feature: 'FR-01-01', result: '显示资料' }],
    nonFunctional: [],
    pending: [],
    questions: [],
    prototype: { status: 'ready', pages: [{ id: 'P-01', title: '资料列表' }] },
  }
}

function documentResult(input) {
  return {
    title: `${input.project.name} 需求方案`,
    subtitle: '资料归档与查询业务方案',
    conflicts: [],
    sections: input.sectionOutline.map((section) => {
      if (section.id === 'intro') {
        return {
          ...section,
          blocks: [
            { type: 'paragraph', text: '1.1 编写目的：明确资料归档范围。' },
            {
              type: 'paragraph',
              text: '1.2 本期范围与边界：覆盖资料录入与查询。',
            },
            { type: 'paragraph', text: '1.3 关键业务术语：资料即归档文件。' },
            { type: 'paragraph', text: '1.4 依据与参考资料：项目沟通纪要。' },
          ],
        }
      }
      if (section.id === 'scope') {
        return {
          ...section,
          blocks: [
            {
              type: 'table',
              headers: ['编号', '名称', '需求描述', '业务规则', '异常与验收'],
              rows: [
                [
                  'FR-01-01',
                  '查询资料',
                  '业务人员按分类检索已归档资料并查看结果',
                  '仅显示已生效资料，支持按名称过滤',
                  '无匹配结果时给出明确空态提示并展示全部可查项',
                ],
              ],
            },
            { type: 'heading', level: 3, text: '业务联动' },
            { type: 'bullets', items: ['资料归档后自动出现在查询列表。'] },
            { type: 'heading', level: 3, text: '关键边界' },
            {
              type: 'bullets',
              items: [
                '单页只展示已生效的资料记录。',
                '已归档作废的历史资料默认不进入默认结果。',
              ],
            },
            { type: 'heading', level: 3, text: '走查与待确认' },
            {
              type: 'bullets',
              items: [
                '核对无检索结果时的提示文案是否明确。',
                '核对跨模块跳转返回时查询条件是否保留。',
              ],
            },
          ],
        }
      }
      return {
        ...section,
        blocks: [{ type: 'paragraph', text: '资料归档后按名称分类查询展示' }],
      }
    }),
  }
}

test('撰写提示包含已确认需求、原型和预分配编号', () => {
  const input = payload()
  const prompt = buildDocumentPrompt(input)
  assert.match(prompt, /FR-01-01/)
  assert.match(prompt, /AC-01/)
  assert.match(prompt, /资料列表/)
})

test('校验失败反馈会要求逐项修复并重新提交', () => {
  const prompt = buildDocumentPrompt({
    ...payload(),
    repairFeedback: '4.1 功能表缺少 AC-01 对应关系',
  })
  assert.match(prompt, /上一轮校验未通过/)
  assert.match(prompt, /4\.1 功能表缺少 AC-01 对应关系/)
  assert.match(prompt, /修复并重交/)
})

test('拒绝缺少固定文档输入的载荷', () => {
  assert.throws(() => validatePayload({}), /audience/)
  assert.throws(
    () => validatePayload({ ...payload(), requirements: [] }),
    /没有纳入的功能需求/,
  )
})

test('用注入的假 Pi 会话验证结构化工具输出，不调用模型', async () => {
  const input = payload()
  const expected = documentResult(input)
  let prompt = ''
  const fakeSdk = {
    createAgentSession: async ({ customTools }) => ({
      session: {
        prompt: async (text) => {
          prompt = text
          await customTools[0].execute('tool-call', expected)
          const again = await customTools[0].execute('tool-call', {
            ...expected,
            title: '第二次提交',
          })
          assert.equal(again.details.ok, false)
          assert.match(again.content[0].text, /不要重复调用/)
        },
      },
    }),
    DefaultResourceLoader: class {
      async reload() {}
    },
    SessionManager: { inMemory: () => ({}) },
  }

  const result = await generateDocument(input, {
    sdk: fakeSdk,
    checkConfig: () => ({ ok: true, missing: [] }),
    modelExists: () => true,
    resolveModel: async () => ({
      ref: 'provider/model',
      runtime: {},
      model: {},
    }),
    modelFailure: () => null,
    thinkingLevel: () => 'off',
  })

  assert.equal(result.ok, true)
  assert.equal(result.model, 'provider/model')
  assert.deepEqual(result.data, expected)
  assert.match(prompt, /submit_requirement_document/)
  assert.match(prompt, /资料列表/)
  assert.deepEqual(
    result.data.sections.map((section) => section.id),
    input.sectionOutline.map((section) => section.id),
  )
})

test('Node 预检直接打回客户版含黑话或漏写引言子节的草稿', async () => {
  const input = payload()
  const badDraft = documentResult(input)
  badDraft.sections[0].blocks = [
    { type: 'paragraph', text: '通过 SQL 查询资料。' },
  ]
  let callCount = 0
  let feedback = ''
  const fakeSdk = {
    createAgentSession: async ({ customTools }) => ({
      session: {
        prompt: async () => {
          callCount += 1
          const first = await customTools[0].execute('t1', badDraft)
          assert.equal(first.details.ok, false)
          feedback = first.content[0].text
          const second = await customTools[0].execute(
            't2',
            documentResult(input),
          )
          assert.equal(second.details.ok, true)
        },
      },
    }),
    DefaultResourceLoader: class {
      async reload() {}
    },
    SessionManager: { inMemory: () => ({}) },
  }

  const result = await generateDocument(input, {
    sdk: fakeSdk,
    checkConfig: () => ({ ok: true, missing: [] }),
    modelExists: () => true,
    resolveModel: async () => ({ ref: 'p/m', runtime: {}, model: {} }),
    modelFailure: () => null,
    thinkingLevel: () => 'off',
  })
  assert.equal(callCount, 1)
  assert.match(feedback, /引言缺少 1\.1/)
  assert.match(feedback, /技术黑话/)
  assert.equal(result.ok, true)
})

test('撰写提示词支持按需拼入本次生成附加要求', () => {
  const withoutExtra = buildDocumentPrompt({
    ...payload(),
    extraInstruction: '   ',
  })
  assert.equal(withoutExtra.includes('本次人工附加写作要求'), false)

  const withExtra = buildDocumentPrompt({
    ...payload(),
    extraInstruction: '面向医疗客户重点突出资质审批与合规留痕说明',
  })
  assert.match(withExtra, /本次人工附加写作要求/)
  assert.match(withExtra, /面向医疗客户重点突出资质审批与合规留痕说明/)
})
