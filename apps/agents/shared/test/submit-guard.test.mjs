/**
 * 契约测试：
 * - 提交不通过硬规则时不保存，把原因回传模型重写；连续打回到上限就终止；
 * - 成功后不再接受重复提交；
 * - 工时五岗位齐全且合计在配置区间；成长草案不带敏感信息、变体编码必须真实。
 */
import assert from 'node:assert/strict'
import test from 'node:test'
import {
  createSubmitGuard,
  findPii,
  validateClosureReview,
  validateEstimate,
  validateGrowthDraft,
  validateRequirementSubmission,
} from '../src/submit-guard.js'

const FULL_HOURS = { product: 2, design: 2, frontend: 8, backend: 12, test: 4 }

test('提交闸门：打回后重写成功才保存，成功后拒绝重复提交', () => {
  const guard = createSubmitGuard(validateEstimate)
  const rejected = guard.submit({ estimate: { product: 1 } })
  assert.equal(rejected.ok, false)
  assert.match(rejected.text, /提交被打回（第 1\/3 次）/)
  assert.equal(guard.state.captured, null)

  const accepted = guard.submit({ estimate: FULL_HOURS })
  assert.equal(accepted.ok, true)
  assert.equal(guard.state.captured.estimate.test, 4)

  const again = guard.submit({ estimate: FULL_HOURS })
  assert.equal(again.ok, false)
  assert.match(again.text, /不要重复调用/)
})

test('提交闸门：连续打回三次终止运行且不保存', () => {
  const guard = createSubmitGuard(() => ['有问题'])
  assert.equal(guard.submit({}).fatal, undefined)
  assert.equal(guard.submit({}).fatal, undefined)
  const third = guard.submit({})
  assert.equal(third.fatal, true)
  assert.match(guard.state.fatal, /连续 3 次/)
  assert.equal(guard.state.captured, null)
})

test('工时：五岗位必须齐全且合计在配置区间', () => {
  assert.deepEqual(validateEstimate({ estimate: FULL_HOURS }), [])
  assert.match(
    validateEstimate({
      estimate: { product: 2, design: 2, frontend: 8, backend: 12 },
    })[0],
    /测试岗位/,
  )
  assert.match(
    validateEstimate({ estimate: { ...FULL_HOURS, test: -1 } })[0],
    /测试岗位/,
  )
  assert.match(
    validateEstimate({ estimate: { ...FULL_HOURS, backend: 100 } })[0],
    /4~80/,
  )
  assert.deepEqual(validateEstimate({}), ['缺少 estimate 五个岗位的工时'])
})

const BASE_DRAFT = {
  code: 'CRM-LEAD-01',
  name: '线索分配',
  statement: '按区域分配线索',
  module_path: '营销/线索',
  sanitized_text: '脱敏后的说明',
  promotion_type: 'standard_feature',
  reply: '请复核',
  acceptance: ['能按区域分配线索'],
}

test('成长草案：敏感信息、编码、模块路径、验收标准、变体编码', () => {
  assert.deepEqual(validateGrowthDraft(BASE_DRAFT), [])
  assert.match(
    validateGrowthDraft({
      ...BASE_DRAFT,
      sanitized_text: '联系人 13800000000',
    })[0],
    /手机号/,
  )
  assert.deepEqual(validateGrowthDraft({ ...BASE_DRAFT, code: 'crm_lead' }), [
    '建议编码只能由大写字母、数字和短横线组成',
  ])
  assert.deepEqual(
    validateGrowthDraft({ ...BASE_DRAFT, module_path: '营销' }),
    ['模块路径必须写成「业务域/模块」两段'],
  )
  assert.deepEqual(validateGrowthDraft({ ...BASE_DRAFT, acceptance: [] }), [
    '验收标准至少 1 条，当前 0 条',
  ])
  assert.match(
    validateGrowthDraft({
      ...BASE_DRAFT,
      promotion_type: 'feature_variant',
    })[0],
    /必须填参考清单/,
  )
  assert.deepEqual(
    validateGrowthDraft(
      {
        ...BASE_DRAFT,
        promotion_type: 'feature_variant',
        similar_atom_code: 'A-1',
      },
      ['A-1'],
    ),
    [],
  )
  assert.match(
    validateGrowthDraft({ ...BASE_DRAFT, similar_atom_code: 'FAKE-1' })[0],
    /严禁编造/,
  )
})

test('敏感信息识别不误伤金额与短编号', () => {
  assert.equal(findPii('金额 1234.56 元'), null)
  assert.equal(findPii('工号 10086，共 3 条'), null)
  assert.match(findPii('身份证 11010119900307123X'), /身份证号/)
  assert.match(findPii('邮箱 a.b@example.com'), /邮箱/)
})

const BASE_ISSUE = {
  title: '缺少财务复核节点',
  dimension: '异常与退回',
  severity: 'blocker',
  requirement_ids: [],
  evidence: '需求只描述客服发起退款。',
  suggestion: '补充财务复核与驳回分支。',
  suggested_answers: [
    '财务复核不通过时退回客服补充材料',
    '（增范围/另计工时）新增财务复核节点',
  ],
}

test('闭环审核：初审条数、六个维度、补齐答案与黑话', () => {
  const draft = {
    verdict: 'gaps',
    summary: '方案仍有缺口。',
    issues: [BASE_ISSUE],
  }
  const many = Array.from({ length: 7 }, () => BASE_ISSUE)
  assert.deepEqual(validateClosureReview(draft), [])
  assert.match(
    validateClosureReview({ ...draft, issues: many })[0],
    /初审最多报 6 条/,
  )
  assert.deepEqual(
    validateClosureReview({ ...draft, issues: many }, { round: 2 }),
    [],
  )
  assert.match(
    validateClosureReview({
      ...draft,
      issues: [{ ...BASE_ISSUE, dimension: '业务流程' }],
    })[0],
    /不在六个维度里/,
  )
  assert.match(
    validateClosureReview({
      ...draft,
      issues: [{ ...BASE_ISSUE, suggested_answers: [] }],
    })[0],
    /补齐答案要 2~3 条/,
  )
  assert.match(
    validateClosureReview({
      ...draft,
      issues: [{ ...BASE_ISSUE, title: '接口文档缺失' }],
    })[0],
    /技术黑话/,
  )
  assert.match(
    validateClosureReview({ ...draft, summary: '' })[0],
    /summary 不能为空/,
  )
})

// ---------------------------------------------------------------- 需求装配

const QUESTION = {
  question: '商品价格是否含税？',
  why: '影响下单结算口径',
  options: [
    {
      label: '按含税价录入',
      value: '商品价格按含税价录入，下单直接取该价结算',
    },
    { label: '按不含税价录入', value: '商品价格按不含税价录入，下单另加税率' },
  ],
}

const FEATURE = {
  module_l1: '商品管理',
  name: '新增商品',
  origin: 'greenfield',
  priority: 'P1',
  terminal: 'PC后台',
  role: '商品管理员',
  layer: 'frontend',
  page: '商品列表页',
  acceptance: ['新增商品保存后列表显示最新内容'],
}

test('需求装配：澄清阶段只准提问题，且问题与选项必须合规', () => {
  const ok = {
    questions: [QUESTION, { ...QUESTION, question: '是否需要价格审核？' }],
  }
  assert.deepEqual(validateRequirementSubmission(ok, { phase: 'clarify' }), [])

  assert.match(
    validateRequirementSubmission(
      { ...ok, system_features: [FEATURE] },
      { phase: 'clarify' },
    )[0],
    /澄清阶段不要提交功能清单/,
  )
  assert.match(
    validateRequirementSubmission(ok, {
      phase: 'clarify',
      clarifyRounds: 2,
    })[0],
    /已经连续追问 2 轮/,
  )
  assert.match(
    validateRequirementSubmission(
      { questions: [QUESTION] },
      { phase: 'clarify' },
    )[0],
    /澄清问题要 2~4 条/,
  )
  const noWhy = { ...QUESTION, why: '' }
  assert.match(
    validateRequirementSubmission(
      { questions: [noWhy, QUESTION] },
      { phase: 'clarify' },
    )[0],
    /必须说明为什么要确认/,
  )
})

test('需求装配：选项标题字数、空泛说法、货币金额与技术黑话都打回', () => {
  const withOptions = (options) =>
    validateRequirementSubmission(
      {
        questions: [
          { ...QUESTION, options },
          { ...QUESTION, question: '是否需要价格审核？' },
        ],
      },
      { phase: 'clarify' },
    )
  assert.match(
    withOptions([
      { label: '含税', value: '按含税价' },
      { label: '不含税价', value: '按不含税价' },
    ])[0],
    /要 4~12 字/,
  )
  assert.match(
    withOptions([
      { label: '视情况而定', value: '一期需要积分商城' },
      { label: '暂不明确', value: '一期不做积分商城' },
    ])[0],
    /空泛说法/,
  )
  assert.match(
    withOptions([
      { label: '按含税价录入', value: '每单优惠 100 元' },
      { label: '按不含税价录入', value: '按不含税价录入' },
    ])[0],
    /货币金额/,
  )
  assert.match(
    withOptions([
      { label: '调用接口同步', value: '通过 API 接口同步库存' },
      { label: '按不含税价录入', value: '按不含税价录入' },
    ])[0],
    /技术黑话/,
  )
  assert.match(
    withOptions([
      { label: '按含税价录入', value: '' },
      { label: '按不含税价录入', value: '按不含税价录入' },
    ])[0],
    /缺少完整确认口径/,
  )
})

test('需求装配：新增功能的枚举、必填、页面与验收标准', () => {
  const ctx = { endpoints: ['PC后台'], projectName: '门店订货平台' }
  const check = (feature) =>
    validateRequirementSubmission(
      { system_features: [{ ...FEATURE, ...feature }] },
      ctx,
    )
  assert.deepEqual(check({}), [])

  assert.match(check({ origin: 'custom' })[0], /origin 只能是/)
  assert.match(check({ priority: 'high' })[0], /priority 只能是/)
  assert.match(check({ terminal: '' })[0], /缺少使用端/)
  assert.match(check({ terminal: '小程序' })[0], /不在项目适用终端里/)
  assert.match(check({ role: '' })[0], /缺少主要使用角色/)
  assert.match(check({ layer: 'fullstack' })[0], /layer 只能是/)
  assert.match(check({ page: '' })[0], /必须填所属页面/)
  assert.match(check({ page: '门店订货平台' })[0], /只是项目名或模块名/)
  assert.match(check({ page: '商品管理' })[0], /只是项目名或模块名/)
  assert.deepEqual(check({ layer: 'backend', page: '' }), [])
  assert.match(check({ acceptance: [] })[0], /验收标准要 1~2 条/)
  assert.match(
    check({ origin: 'reuse', atom_code: '' })[0],
    /必须填命中的标准功能编码/,
  )
  assert.deepEqual(check({ origin: 'reuse', atom_code: 'REQ-1' }), [])
  assert.match(check({ description: '每单补贴 50 元' })[0], /货币金额/)
})

test('需求装配：修改与移除只要求指向已有需求，流程至少两个节点', () => {
  const update = {
    ...FEATURE,
    op: 'update',
    target_code: 'PRJ-1',
    terminal: '',
    page: '',
  }
  assert.deepEqual(
    validateRequirementSubmission({ system_features: [update] }),
    [],
  )
  assert.match(
    validateRequirementSubmission({
      system_features: [{ ...update, target_code: '', target_name: '' }],
    })[0],
    /必须填项目里已有需求的编码或名称/,
  )

  const flow = {
    title: '报货审批',
    steps: [
      { label: '门店提交' },
      { label: '店长审批', step_type: 'approval' },
    ],
  }
  assert.deepEqual(validateRequirementSubmission({ flows: [flow] }), [])
  assert.match(
    validateRequirementSubmission({
      flows: [{ ...flow, steps: [flow.steps[0]] }],
    })[0],
    /至少要 2 个节点/,
  )
  assert.match(
    validateRequirementSubmission({
      flows: [
        { ...flow, steps: [{ label: 'a' }, { label: 'b', step_type: 'todo' }] },
      ],
    })[0],
    /step_type 只能是/,
  )
})
