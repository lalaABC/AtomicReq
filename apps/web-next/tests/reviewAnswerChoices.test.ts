import assert from 'node:assert/strict'
import test from 'node:test'
import {
  applySavedAnswer,
  buildAnswerPatch,
  buildQuestionChoiceGroups,
  canSaveAnswer,
  effectiveDraft,
  isAnswered,
  isDraftDirty,
  normalizeAnswerText,
  questionDraftKey,
  questionKey,
  questionStatusPresentation,
} from '../src/pages/projects/scope-review/answerChoices.ts'

function choiceLabels(question: string, groupIndex = 0): string[] {
  return buildQuestionChoiceGroups(question)[groupIndex].choices.map(
    (choice) => choice.label,
  )
}

test('商家经营模式问题给出单商家自营与多商家入驻的易懂选项', () => {
  const groups = buildQuestionChoiceGroups(
    '客户是单商家自己卖货，还是多商家入驻平台？',
  )
  assert.equal(groups.length, 1)
  assert.equal(groups[0].id, 'merchant-model')
  assert.deepEqual(
    groups[0].choices.map((choice) => choice.label),
    ['单商家自营', '多商家入驻'],
  )
  assert.ok(
    groups[0].choices.every((choice) => Boolean(choice.hint)),
    '每个参考选项都应带业务解释',
  )
})

test('配送运力问题给自营骑手与第三方配送选项', () => {
  const groups = buildQuestionChoiceGroups('配送用自营骑手，还是找第三方配送？')
  assert.equal(groups.length, 1)
  assert.equal(groups[0].id, 'delivery-model')
  assert.deepEqual(
    groups[0].choices.map((choice) => choice.label),
    ['自营骑手', '第三方配送'],
  )
})

test('同一题同时问商家模式与配送方式时两组选项都保留', () => {
  const groups = buildQuestionChoiceGroups(
    '商家是自己单店自营还是多商家入驻？配送用自营骑手还是第三方配送？',
  )
  assert.deepEqual(
    groups.map((group) => group.id),
    ['merchant-model', 'delivery-model'],
  )
  assert.deepEqual(
    choiceLabels(
      groups[0].id === 'merchant-model' ? '商家单商家自营还是多商家入驻？' : '',
    ),
    ['单商家自营', '多商家入驻'],
  )
})

test('通用问题里的还是选项按原文提取，不附加行业猜测', () => {
  const groups = buildQuestionChoiceGroups(
    '客户希望先做微信小程序，还是先做电脑后台？',
  )
  assert.equal(groups.length, 1)
  assert.equal(groups[0].id, 'explicit')
  assert.deepEqual(
    groups[0].choices.map((choice) => choice.label),
    ['先做微信小程序', '先做电脑后台'],
  )
})

test('冒号后列出的通用选项可提取，并与是否型提示区分', () => {
  assert.deepEqual(
    choiceLabels('客户常用的支付方式有哪些：微信支付、支付宝、银行卡？'),
    ['微信支付', '支付宝', '银行卡'],
  )
  const groups = buildQuestionChoiceGroups(
    '是否支持以下支付方式：微信支付、支付宝？',
  )
  assert.equal(groups[0].id, 'explicit')
  assert.deepEqual(
    groups[0].choices.map((choice) => choice.label),
    ['微信支付', '支付宝'],
  )
})

test('是否型问题给出明确的二选一参考项', () => {
  assert.deepEqual(choiceLabels('项目是否需要对接电子发票？'), [
    '需要',
    '不需要',
  ])
  assert.deepEqual(choiceLabels('客户当前有没有自己的配送团队？'), [
    '有',
    '没有',
  ])
  assert.deepEqual(choiceLabels('现有系统能不能导出会员数据？'), [
    '可以',
    '不可以',
  ])
})

test('未知开放问题不凭空生成选项，保留直接输入', () => {
  assert.deepEqual(buildQuestionChoiceGroups('会员积分按什么规则抵扣？'), [])
  assert.deepEqual(buildQuestionChoiceGroups('商家端需要哪些权限？'), [])
  assert.deepEqual(buildQuestionChoiceGroups('   '), [])
})

test('草稿与已保存回答分开，空白和未变化不能提交', () => {
  assert.equal(normalizeAnswerText('  客户确认\r\n需要  '), '客户确认\n需要')
  assert.equal(isAnswered('   '), false)
  assert.equal(isAnswered('客户确认'), true)
  assert.equal(effectiveDraft('原回答', undefined), '原回答')
  assert.equal(effectiveDraft('原回答', '新草稿'), '新草稿')
  assert.equal(isDraftDirty('原回答', '  原回答  '), false)
  assert.equal(isDraftDirty('原回答', '新草稿'), true)
  assert.equal(isDraftDirty(null, undefined), false)

  assert.equal(
    canSaveAnswer({
      answer: '原回答',
      draft: '新回答',
      editable: true,
      saving: false,
    }),
    true,
  )
  assert.equal(
    canSaveAnswer({
      answer: '原回答',
      draft: '   ',
      editable: true,
      saving: false,
    }),
    false,
  )
  assert.equal(
    canSaveAnswer({
      answer: '原回答',
      draft: '  原回答  ',
      editable: true,
      saving: false,
    }),
    false,
  )
  assert.equal(
    canSaveAnswer({
      answer: '原回答',
      draft: '新回答',
      editable: false,
      saving: false,
    }),
    false,
  )
  assert.equal(
    canSaveAnswer({
      answer: '原回答',
      draft: '新回答',
      editable: true,
      saving: true,
    }),
    false,
  )
  assert.equal(
    canSaveAnswer({
      answer: null,
      draft: ' 新回答 ',
      editable: true,
      saving: false,
    }),
    true,
  )
})

test('状态区分空白、待保存、已答可修改、只读、保存中、错误与清空', () => {
  assert.deepEqual(
    questionStatusPresentation({
      answer: null,
      draft: undefined,
      editable: true,
      saving: false,
      error: null,
    }),
    { kind: 'blank', label: '待填写', tone: 'neutral' },
  )
  assert.deepEqual(
    questionStatusPresentation({
      answer: null,
      draft: '客户确认需要',
      editable: true,
      saving: false,
      error: null,
    }),
    { kind: 'draft', label: '待保存', tone: 'info' },
  )
  assert.deepEqual(
    questionStatusPresentation({
      answer: '客户确认需要',
      draft: undefined,
      editable: true,
      saving: false,
      error: null,
    }),
    { kind: 'answered', label: '已答 · 可修改', tone: 'success' },
  )
  assert.deepEqual(
    questionStatusPresentation({
      answer: '客户确认需要',
      draft: undefined,
      editable: false,
      saving: false,
      error: null,
    }),
    { kind: 'readonly', label: '已答 · 只读', tone: 'success' },
  )
  assert.deepEqual(
    questionStatusPresentation({
      answer: null,
      draft: undefined,
      editable: false,
      saving: false,
      error: null,
    }),
    { kind: 'readonly', label: '未答 · 只读', tone: 'neutral' },
  )
  assert.deepEqual(
    questionStatusPresentation({
      answer: null,
      draft: '客户确认需要',
      editable: true,
      saving: true,
      error: null,
    }),
    { kind: 'saving', label: '保存中', tone: 'info' },
  )
  assert.deepEqual(
    questionStatusPresentation({
      answer: null,
      draft: '客户确认需要',
      editable: true,
      saving: false,
      error: '网络错误',
    }),
    { kind: 'error', label: '保存失败', tone: 'error' },
  )
  assert.deepEqual(
    questionStatusPresentation({
      answer: '原回答',
      draft: '',
      editable: true,
      saving: false,
      error: null,
    }),
    { kind: 'cleared', label: '已清空 · 未保存', tone: 'warning' },
  )
})

test('PATCH 只提交 answer，不擅自取消必答语义', () => {
  const patch = buildAnswerPatch('  客户确认需要  ')
  assert.deepEqual(patch, { answer: '客户确认需要' })
  assert.equal(Object.hasOwn(patch, 'required'), false)
})

test('不同项目的草稿键互不串用，回答只更新 run_id 与 index 命中的题', () => {
  assert.equal(questionKey('run-1', 2), 'run-1/2')
  assert.equal(questionDraftKey('project-a', 'run-1', 2), 'project-a::run-1/2')
  assert.notEqual(
    questionDraftKey('project-a', 'run-1', 2),
    questionDraftKey('project-b', 'run-1', 2),
  )

  const source = [
    {
      run_id: 'run-1',
      index: 0,
      question: '商家模式？',
      answer: null,
      required: true,
    },
    {
      run_id: 'run-1',
      index: 1,
      question: '配送方式？',
      answer: '第三方配送',
      required: false,
    },
  ]
  const updated = applySavedAnswer(source, 'run-1', 0, '  单商家自营  ')
  assert.equal(updated?.[0].answer, '单商家自营')
  assert.equal(updated?.[1].answer, '第三方配送')
  assert.equal(source[0].answer, null)
  assert.equal(applySavedAnswer(undefined, 'run-1', 0, '单商家自营'), undefined)

  const cleared = applySavedAnswer(source, 'run-1', 1, '   ')
  assert.equal(cleared?.[1].answer, null)
})
