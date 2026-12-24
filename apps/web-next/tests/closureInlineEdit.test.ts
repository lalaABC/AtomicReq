import assert from 'node:assert/strict'
import test from 'node:test'
import { buildQuestionChoiceGroups } from '../src/pages/projects/scope-review/answerChoices.ts'
import {
  appendAcceptanceOverride,
  appendAuthoritativeClarification,
  appendGlobalBriefClarification,
  appendScopeClarification,
  isAcceptanceIssue,
  isScopeExpandingOption,
  minimalScopeOptionOf,
} from '../src/pages/projects/scope-review/scopeClarification.ts'

function choiceGroups(question: string): { id: string; labels: string[] }[] {
  return buildQuestionChoiceGroups(question).map((group) => ({
    id: group.id,
    labels: group.choices.map((choice) => choice.label),
  }))
}

test('商城原题只给商家模式选项，不混入配送猜测', () => {
  assert.deepEqual(
    choiceGroups(
      '咱们这个商城是只卖自己一家的商品（单商家自营），还是以后会拉其他商家入驻一起卖？这会影响订单和结算的做法。',
    ),
    [
      {
        id: 'merchant-model',
        labels: ['单商家自营', '多商家入驻'],
      },
    ],
  )
})

test('骑手原题只给配送方式选项，不混入商家模式猜测', () => {
  assert.deepEqual(
    choiceGroups(
      '骑手是咱们平台自己招募管理的配送队伍，还是想接达达、闪送这类第三方跑腿？',
    ),
    [
      {
        id: 'delivery-model',
        labels: ['自营骑手', '第三方配送'],
      },
    ],
  )
})

test('明确枚举、明确二选一和是否题都能识别', () => {
  assert.deepEqual(
    choiceGroups('客户收通知的方式，选项：短信、邮件、站内信？'),
    [
      {
        id: 'explicit',
        labels: ['短信', '邮件', '站内信'],
      },
    ],
  )
  assert.deepEqual(choiceGroups('客户希望先做微信小程序，还是先做电脑后台？'), [
    {
      id: 'explicit',
      labels: ['先做微信小程序', '先做电脑后台'],
    },
  ])
  assert.deepEqual(choiceGroups('项目是否需要对接电子发票？'), [
    {
      id: 'yes-no',
      labels: ['需要', '不需要'],
    },
  ])
})

test('二选一有确切短选项时保留答案文本，名词背景不触发模式标准选项', () => {
  assert.deepEqual(choiceGroups('自营商家的结算周期是周结还是月结？'), [
    {
      id: 'explicit',
      labels: ['周结', '月结'],
    },
  ])
  assert.deepEqual(choiceGroups('第三方配送的通知方式是短信还是邮件？'), [
    {
      id: 'explicit',
      labels: ['短信', '邮件'],
    },
  ])
  assert.deepEqual(
    choiceGroups('自营商家用第三方配送时，签收方式是拍照还是签名？'),
    [
      {
        id: 'explicit',
        labels: ['拍照', '签名'],
      },
    ],
  )
})

test('开放题和开放引用不凭空生成选项', () => {
  assert.deepEqual(choiceGroups('骑手送达后由谁复核异常？'), [])
  assert.deepEqual(choiceGroups('请说明自营商家入驻时需提交哪些材料？'), [])
  assert.deepEqual(
    choiceGroups('客户原话是“先做商城”，“骑手后面再说”，怎么安排？'),
    [],
  )
})

test('补充说明保留项目原文，未覆盖时保留继承的标准说明，重试同一条不会重复追加', () => {
  const effective_scope = { description: '标准范围', roles: [], terminals: [] }
  const existing = { description: '现有项目范围', effective_scope }
  assert.equal(
    appendScopeClarification(existing, ' 由运营验收。 '),
    '现有项目范围\n\n由运营验收。',
  )
  const inherited = appendScopeClarification(
    { description: null, effective_scope },
    '由运营验收。',
  )
  assert.equal(inherited, '标准范围\n\n由运营验收。')
  assert.equal(
    appendScopeClarification({ description: inherited }, '由运营验收。'),
    inherited,
  )
  assert.equal(
    appendScopeClarification({ description: '' }, '由运营验收。'),
    '由运营验收。',
  )
})

test('验收缺口直接写入 acceptance_overrides，普通缺口写入带覆盖标记的最新确认口径', () => {
  assert.equal(
    isAcceptanceIssue({
      dimension: '结束与验收',
      title: '缺少可验收的完成标准',
    }),
    true,
  )
  assert.equal(
    isAcceptanceIssue({ dimension: '发起与角色', title: '权限未说明' }),
    false,
  )
  assert.deepEqual(
    appendAcceptanceOverride(
      { acceptance_overrides: [] },
      '页面打开展示完整价目',
    ),
    ['页面打开展示完整价目'],
  )
  assert.deepEqual(
    appendAcceptanceOverride(
      { acceptance_overrides: ['页面打开展示完整价目'] },
      '页面打开展示完整价目',
    ),
    ['页面打开展示完整价目'],
  )
  assert.equal(
    appendAuthoritativeClarification(
      { description: '旧描述含更新时间' },
      '不展示更新时间',
    ),
    '旧描述含更新时间\n\n【已确认最新口径（若与前文冲突以此为准）】不展示更新时间',
  )
})

test('最小范围一键补齐严格过滤增范围选项，防止范围蔓延', () => {
  assert.equal(
    isScopeExpandingOption('（增范围/另计工时）新增点击统计与后台报表'),
    true,
  )
  assert.equal(
    isScopeExpandingOption('本期不做访问统计，保持纯静态零后端'),
    false,
  )
  assert.equal(
    minimalScopeOptionOf({
      title: '统计口径',
      dimension: '前置数据与规则',
      severity: 'blocker',
      requirement_ids: [],
      evidence: '',
      suggestion: '',
      suggested_answers: [
        '（增范围/另计工时）新增点击统计报表',
        '本期不做访问统计，保持纯静态零后端',
      ],
    }),
    '本期不做访问统计，保持纯静态零后端',
  )
  assert.equal(
    minimalScopeOptionOf({
      title: '纯增项',
      dimension: '前置数据与规则',
      severity: 'blocker',
      requirement_ids: [],
      evidence: '',
      suggestion: '',
      suggested_answers: ['（增范围/另计工时）仅此一项'],
    }),
    null,
  )
})

test('全局项目缺口补充将口径追加到 initial_brief，重复提交不重复追加', () => {
  const once = appendGlobalBriefClarification(
    '做一个商城系统',
    '结算周期未明确',
    '按自然月 T+15 结算',
  )
  assert.equal(
    once,
    '做一个商城系统\n【已确认项目口径】结算周期未明确：按自然月 T+15 结算',
  )
  assert.equal(
    appendGlobalBriefClarification(
      once,
      '结算周期未明确',
      '按自然月 T+15 结算',
    ),
    once,
  )
  assert.equal(
    appendGlobalBriefClarification(
      null,
      '结算周期未明确',
      '按自然月 T+15 结算',
    ),
    '【已确认项目口径】结算周期未明确：按自然月 T+15 结算',
  )
})
