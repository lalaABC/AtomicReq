import assert from 'node:assert/strict'
import test from 'node:test'
import {
  buildQuestionAnswerBody,
  formatAnswerForMessage,
  formatEndpointsAnswer,
  formatTechStackAnswer,
  groupQuestionsByRun,
  optionAnswerValue,
  parseEndpointsAnswer,
  parseTechStackAnswer,
  questionKind,
  questionStateKey,
} from '../src/pages/projects/agent-panel/questionCards.ts'

test('按 run 分组并按题号排序，供消息内题卡渲染', () => {
  const data = [
    {
      run_id: 'run-b',
      index: 0,
      question: 'B 题',
      options: [],
      answer: null,
      required: true,
    },
    {
      run_id: 'run-a',
      index: 1,
      question: 'A 第二题',
      options: [],
      answer: '已确认',
      required: false,
    },
    {
      run_id: 'run-a',
      index: 0,
      question: 'A 第一题',
      options: [],
      answer: null,
      required: true,
    },
  ]
  const grouped = groupQuestionsByRun(data)
  assert.deepEqual([...grouped.keys()], ['run-b', 'run-a'])
  assert.deepEqual(
    grouped.get('run-a')?.map((item) => item.question),
    ['A 第一题', 'A 第二题'],
  )
  assert.equal(grouped.get('run-b')?.length, 1)
})

test('作答与跳过的 PATCH 体：作答撤必答并写结论，跳过只撤必答', () => {
  assert.deepEqual(buildQuestionAnswerBody('客户确认需要此功能'), {
    answer: '客户确认需要此功能',
    required: false,
  })
  assert.deepEqual(buildQuestionAnswerBody(null), { required: false })
})

test('选项提交值空 value 时回退 label', () => {
  assert.equal(
    optionAnswerValue({ label: '只要小程序', value: '  ' }),
    '只要小程序',
  )
  assert.equal(
    optionAnswerValue({ label: '只要小程序', value: '只要微信小程序' }),
    '只要微信小程序',
  )
})

test('自动续聊消息里的答案补上可读选项标题，自由输入原样保留', () => {
  const options = [
    {
      label: '只要小程序',
      value: '只做微信小程序，不需要电脑后台',
      impact: '-8h 定制',
    },
  ]
  assert.equal(
    formatAnswerForMessage('只做微信小程序，不需要电脑后台', options),
    '只要小程序（只做微信小程序，不需要电脑后台）',
  )
  assert.equal(
    formatAnswerForMessage('客户自己补充的口径', options),
    '客户自己补充的口径',
  )
  assert.equal(questionStateKey('run-a', 1), 'run-a/1')
})

test('题卡 kind 归一化与端点答案的读写口径', () => {
  assert.equal(questionKind({ kind: 'endpoints' } as never), 'endpoints')
  assert.equal(questionKind({ kind: 'table' } as never), 'table')
  assert.equal(questionKind({ kind: 'unknown' } as never), 'single')
  assert.equal(questionKind({} as never), 'single')
  assert.deepEqual(parseEndpointsAnswer('PC Web 管理后台、微信小程序'), [
    'PC Web 管理后台',
    '微信小程序',
  ])
  assert.equal(
    formatEndpointsAnswer(['PC Web 管理后台', '微信小程序']),
    'PC Web 管理后台、微信小程序',
  )
})

test('技术栈答案按「后端：X；客户端：Y；管理端：Z」读写', () => {
  const parts = parseTechStackAnswer(
    '后端：PHP；客户端：Uni-app；管理端：Vue 3',
  )
  assert.deepEqual(parts, {
    backend: 'PHP',
    client: 'Uni-app',
    admin: 'Vue 3',
  })
  assert.equal(
    formatTechStackAnswer(parts),
    '后端：PHP；客户端：Uni-app；管理端：Vue 3',
  )
  assert.deepEqual(parseTechStackAnswer('旧文本没有分组'), {
    backend: '',
    client: '',
    admin: '',
  })
})
