import assert from 'node:assert/strict'
import test from 'node:test'
import type {
  AssemblyCandidate,
  ProjectRequirement,
} from '../src/api/client.ts'
import {
  candidateName,
  computeMergeDiff,
  normalizeScopeName,
  planMergeSync,
} from '../src/pages/projects/agent-panel/scopeIdentity.ts'

const FALLBACK_TEMPLATE_NAME = '导出数据'

function cand(over: Partial<AssemblyCandidate>): AssemblyCandidate {
  return {
    id: 'acand_1',
    run_id: 'arun_1',
    template_id: 'ctmpl_fallback',
    template_code: null,
    template_name: FALLBACK_TEMPLATE_NAME,
    template_version_id: null,
    template_version: null,
    atom_id: null,
    atom_code: null,
    atom_name: null,
    atom_version_id: null,
    semver: null,
    module_id: null,
    object_type: null,
    object_label: null,
    proposed_config: {},
    missing_slots: [],
    reasons: [],
    confidence: 0,
    score: 0,
    status: 'pending_review',
    estimate_total: 0,
    ...over,
  } as AssemblyCandidate
}

function req(over: Partial<ProjectRequirement>): ProjectRequirement {
  return {
    id: 'req_1',
    code: 'ASM-0001',
    name: '已纳入功能',
    status: 'included',
    atom_code: null,
    ...over,
  } as ProjectRequirement
}

test('事故回归：兜底模板名相同、业务功能名不同的候选不得互相判重', () => {
  const list = [
    cand({ id: 'c1', object_label: '微信授权登录与手机号绑定' }),
    cand({ id: 'c2', object_label: '科室医生号源查询与预约挂号' }),
    cand({ id: 'c3', object_label: '医保结算对账与明细导出' }),
  ]
  const diff = computeMergeDiff(list, [])

  assert.equal(diff.willAdd.length, 3, '三条不同功能都应进入本次新增')
  assert.equal(diff.skipped.length, 0, '不得因模板名相同而判为重复')
  assert.deepEqual(
    diff.entries.map((entry) => entry.title),
    [
      '微信授权登录与手机号绑定',
      '科室医生号源查询与预约挂号',
      '医保结算对账与明细导出',
    ],
    '清单展示的应是业务功能名，不是兜底模板名',
  )
})

test('候选标题取真实业务功能名，兜底模板名只在没有任何功能名时兜底', () => {
  assert.equal(
    candidateName(
      cand({
        proposed_config: { name: '医保结算对账与明细导出' },
        object_label: '旧标签',
      }),
    ),
    '医保结算对账与明细导出',
    'AI 写入的 proposed_config.name 优先',
  )
  assert.equal(
    candidateName(cand({ object_label: '退费申请与审核' })),
    '退费申请与审核',
  )
  assert.equal(
    candidateName(cand({ object_label: null, atom_name: '数据范围权限' })),
    '数据范围权限',
  )
  assert.equal(
    candidateName(cand({ object_label: null })),
    FALLBACK_TEMPLATE_NAME,
    '没有业务功能名时才退回模板名',
  )
  assert.equal(
    candidateName(cand({ object_label: null, template_name: null })),
    '未命名候选',
  )
})

test('没有标准功能编码的库外共创项不因编码为空而被判重', () => {
  const list = [
    cand({ id: 'c1', object_label: '医保电子凭证激活与展码', atom_code: null }),
    cand({ id: 'c2', object_label: '就诊人（亲情账户）管理', atom_code: null }),
  ]
  const diff = computeMergeDiff(list, [])

  assert.equal(diff.willAdd.length, 2)
  assert.equal(diff.skipped.length, 0)
})

test('与已纳入清单真实重名（忽略空白、标点与大小写）才跳过，并说明保留在待审池', () => {
  const list = [
    cand({ id: 'c1', object_label: '退费申请 与审核' }),
    cand({ id: 'c2', object_label: '停诊与号源变更处理' }),
  ]
  const diff = computeMergeDiff(list, [req({ name: '退费申请与审核' })])

  assert.deepEqual(
    diff.willAdd.map((c) => c.id),
    ['c2'],
  )
  assert.deepEqual(
    diff.skipped.map((c) => c.id),
    ['c1'],
  )
  assert.match(diff.entries[0].duplicateReason ?? '', /保留在待审池/)
})

test('与已纳入清单同标准功能编码（大小写不敏感）才跳过', () => {
  const list = [
    cand({
      id: 'c1',
      object_label: '医保结算对账',
      atom_code: 'req-gen-export-excel',
    }),
    cand({
      id: 'c2',
      object_label: '数据范围权限',
      atom_code: 'REQ-GEN-IAM-DATA-SCOPE',
    }),
  ]
  const diff = computeMergeDiff(list, [
    req({ name: 'Excel 导出', atom_code: 'REQ-GEN-EXPORT-EXCEL' }),
  ])

  assert.deepEqual(
    diff.willAdd.map((c) => c.id),
    ['c2'],
  )
  assert.deepEqual(
    diff.skipped.map((c) => c.id),
    ['c1'],
  )
})

test('待审池内真实同名功能只保留一条，另一条跳过而不是被拒绝', () => {
  const list = [
    cand({ id: 'c1', object_label: '库存实时查询' }),
    cand({ id: 'c2', object_label: '库存实时查询' }),
  ]
  const diff = computeMergeDiff(list, [])
  const plan = planMergeSync(diff)

  assert.deepEqual(
    diff.willAdd.map((c) => c.id),
    ['c1'],
  )
  assert.deepEqual(
    diff.skipped.map((c) => c.id),
    ['c2'],
  )
  assert.deepEqual(
    plan.approve.map((c) => c.id),
    ['c1'],
  )
  assert.deepEqual(plan.reject, [], '批量同步不得替用户拒绝任何候选')
})

test('批量同步计划只采纳新增项，判重项一律不产生拒绝请求', () => {
  const diff = computeMergeDiff(
    [
      cand({ id: 'c1', object_label: '功能甲' }),
      cand({ id: 'c2', object_label: '功能乙' }),
    ],
    [req({ name: '功能甲' })],
  )
  const plan = planMergeSync(diff)

  assert.deepEqual(
    plan.approve.map((c) => c.id),
    ['c2'],
  )
  assert.equal(plan.reject.length, 0, '判重项必须留在待审池，不能被自动拒绝')
})

test('名称去重键与服务端同口径：忽略空白、标点与大小写', () => {
  assert.equal(normalizeScopeName('导出 数据'), normalizeScopeName('导出数据'))
  assert.equal(normalizeScopeName('导出-数据'), normalizeScopeName('导出数据'))
  assert.equal(normalizeScopeName('导出·数据'), normalizeScopeName('导出数据'))
  assert.equal(
    normalizeScopeName('就诊人（亲情账户）管理'),
    normalizeScopeName('就诊人亲情账户管理'),
  )
  assert.equal(
    normalizeScopeName('Export Data'),
    normalizeScopeName('exportdata'),
  )
  assert.notEqual(
    normalizeScopeName('导出数据'),
    normalizeScopeName('导入数据'),
  )
  assert.equal(normalizeScopeName(null), '')
  assert.equal(normalizeScopeName(undefined), '')
})

test('中文功能名归一化后不得变成空串（否则名称判重整体失效）', () => {
  assert.equal(
    normalizeScopeName('医保结算对账与明细导出'),
    '医保结算对账与明细导出',
  )
  assert.equal(
    normalizeScopeName('微信授权登录与手机号绑定'),
    '微信授权登录与手机号绑定',
  )
  const diff = computeMergeDiff(
    [
      cand({ id: 'c1', object_label: '医保结算对账与明细导出' }),
      cand({ id: 'c2', object_label: '微信授权登录与手机号绑定' }),
    ],
    [req({ name: '医保结算对账与明细导出' })],
  )
  assert.deepEqual(
    diff.willAdd.map((c) => c.id),
    ['c2'],
    '中文重名必须能判出来',
  )
})
