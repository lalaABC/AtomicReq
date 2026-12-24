import assert from 'node:assert/strict'
import test from 'node:test'
import type { ProjectDetail, ProjectRequirement } from '../src/api/client.ts'
import {
  deriveProjectPages,
  normalizeStoredPageListState,
  pageIdentityKey,
  resolveRequirementChannel,
  type StoredPageListState,
} from '../src/pages/projects/pageListModel.ts'

const EMPTY_STATE: StoredPageListState = {
  customPages: [],
  excludedPageIds: [],
  channelOverrides: {},
}

function req(over: Partial<ProjectRequirement>): ProjectRequirement {
  return {
    id: 'req_1',
    code: 'ASM-0001',
    name: '功能',
    status: 'included',
    terminal: null,
    custom_module_path: null,
    module_path: null,
    description: null,
    ...over,
  } as ProjectRequirement
}

function project(
  requirements: ProjectRequirement[],
  endpoints: string[],
): ProjectDetail {
  return {
    id: 'prj_test',
    name: '测试项目',
    endpoints,
    requirements,
  } as ProjectDetail
}

const DUAL_ENDPOINTS = ['PC Web 管理后台', '微信小程序']

function channelOfFeature(
  pages: ReturnType<typeof deriveProjectPages>['uiPages'],
  featureName: string,
): string | undefined {
  return pages.find((page) => page.featureNames.includes(featureName))?.channel
}

test('事故回归：端为空时展示查询类功能归移动端，后台管理类归 PC 后台', () => {
  const p = project(
    [
      req({
        id: 'r1',
        name: '医保办事指南展示',
        custom_module_path: '医保便民查询 / 办事指南',
      }),
      req({
        id: 'r2',
        name: '医保药品目录查询',
        custom_module_path: '医保便民查询 / 药品目录',
      }),
      req({
        id: 'r3',
        name: '个人信息与参保状态展示',
        custom_module_path: '个人中心 / 个人资料',
      }),
      req({ id: 'r4', name: '收藏与取消收藏' }),
      req({ id: 'r5', name: '意见反馈' }),
      req({ id: 'r6', name: '内容审核' }),
      req({ id: 'r7', name: '操作日志查询' }),
      req({ id: 'r8', name: '员工账号管理' }),
      req({ id: 'r9', name: 'Excel 导出' }),
      req({
        id: 'r10',
        name: '运营数据看板',
        custom_module_path: '内容运营与数据统计 / 数据看板',
      }),
    ],
    DUAL_ENDPOINTS,
  )
  const { uiPages } = deriveProjectPages(p, EMPTY_STATE)

  for (const name of [
    '医保办事指南展示',
    '医保药品目录查询',
    '个人信息与参保状态展示',
    '收藏与取消收藏',
    '意见反馈',
  ]) {
    assert.equal(
      channelOfFeature(uiPages, name),
      'mobile',
      `${name} 应在移动端`,
    )
  }
  for (const name of [
    '内容审核',
    '操作日志查询',
    '员工账号管理',
    'Excel 导出',
    '运营数据看板',
  ]) {
    assert.equal(
      channelOfFeature(uiPages, name),
      'admin',
      `${name} 应在 PC 后台`,
    )
  }
})

test('需求显式填了使用端时一律尊重端本身，不被名称关键词带偏', () => {
  assert.equal(
    resolveRequirementChannel(
      req({ name: '小程序运营配置', terminal: 'PC Web 管理后台' }),
      project([], DUAL_ENDPOINTS),
    ),
    'admin',
  )
  assert.equal(
    resolveRequirementChannel(
      req({ name: '后台数据导出', terminal: '微信小程序' }),
      project([], DUAL_ENDPOINTS),
    ),
    'mobile',
  )
  assert.equal(
    resolveRequirementChannel(
      req({ name: '实时监控', terminal: '数据大屏' }),
      project([], DUAL_ENDPOINTS),
    ),
    'screen',
  )
})

test('项目没有移动端时不凭空造端，客户端语义也归 PC 后台', () => {
  const p = project(
    [req({ id: 'r1', name: '医保办事指南展示' })],
    ['PC Web 管理后台'],
  )
  assert.equal(deriveProjectPages(p, EMPTY_STATE).uiPages[0].channel, 'admin')
})

test('端为空且语义判不出来时保守归 PC 后台', () => {
  const p = project([req({ id: 'r1', name: '数据处理' })], DUAL_ENDPOINTS)
  assert.equal(deriveProjectPages(p, EMPTY_STATE).uiPages[0].channel, 'admin')
})

test('大屏语义仍归数据大屏', () => {
  const p = project(
    [req({ id: 'r1', name: '实时大屏监控' })],
    [...DUAL_ENDPOINTS, '数据大屏'],
  )
  assert.equal(deriveProjectPages(p, EMPTY_STATE).uiPages[0].channel, 'screen')
})

test('人工改端覆盖自动判定，且不改变页面 ID 与跳过选择', () => {
  const p = project(
    [
      req({
        id: 'r1',
        name: '医保办事指南展示',
        custom_module_path: '医保便民查询 / 办事指南',
      }),
    ],
    DUAL_ENDPOINTS,
  )
  const page = deriveProjectPages(p, EMPTY_STATE).uiPages[0]
  assert.equal(page.channel, 'mobile')
  assert.equal(page.isChannelOverridden, false)

  const overridden = deriveProjectPages(p, {
    ...EMPTY_STATE,
    channelOverrides: { [page.identityKey]: 'admin' },
  }).uiPages[0]
  assert.equal(overridden.channel, 'admin')
  assert.equal(overridden.isChannelOverridden, true)
  assert.equal(overridden.id, page.id, '改端不改变页面 ID')

  const skippedThenOverridden = deriveProjectPages(p, {
    ...EMPTY_STATE,
    excludedPageIds: [page.id],
    channelOverrides: { [page.identityKey]: 'admin' },
  }).uiPages[0]
  assert.equal(
    skippedThenOverridden.includeInPrototype,
    false,
    '改端后原有的跳过选择仍生效',
  )
})

test('旧版带端前缀的页面 ID 迁移到新稳定 ID', () => {
  const p = project(
    [
      req({
        id: 'r1',
        name: '医保办事指南展示',
        custom_module_path: '医保便民查询 / 办事指南',
      }),
    ],
    DUAL_ENDPOINTS,
  )
  const page = deriveProjectPages(p, EMPTY_STATE).uiPages[0]
  const legacyId = `page_mobile::${page.identityKey}`

  const migrated = deriveProjectPages(p, {
    ...EMPTY_STATE,
    excludedPageIds: [legacyId],
  }).uiPages[0]
  assert.equal(migrated.includeInPrototype, false, '旧 ID 的跳过选择不能丢')

  const normalized = normalizeStoredPageListState(p, {
    ...EMPTY_STATE,
    excludedPageIds: [legacyId],
  })
  assert.deepEqual(normalized.excludedPageIds, [page.id])
})

test('页面身份键与端无关，模块与页面名相同即同一页面', () => {
  assert.equal(
    pageIdentityKey('医保便民查询', '办事指南'),
    pageIdentityKey('医保便民查询', '办事指南'),
  )
  assert.notEqual(
    pageIdentityKey('医保便民查询', '办事指南'),
    pageIdentityKey('医保便民查询', '药品目录'),
  )
})
