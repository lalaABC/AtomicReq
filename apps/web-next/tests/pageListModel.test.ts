import assert from 'node:assert/strict'
import test from 'node:test'
import type { ProjectDetail, ProjectRequirement } from '../src/api/client.ts'
import {
  buildGeneratePayloadFromPages,
  type CustomPageDraft,
  deriveProjectPages,
  emptyPageListState,
  loadStoredPageListState,
  normalizeStoredPageListState,
  removeCustomPageState,
  saveStoredPageListState,
  setFeatureLayerState,
  setFeaturePageState,
} from '../src/pages/projects/pageListModel.ts'

function requirement(
  id: string,
  name: string,
  overrides: Partial<ProjectRequirement> = {},
): ProjectRequirement {
  return {
    id,
    code: id.toUpperCase(),
    name,
    atom_id: null,
    atom_code: null,
    atom_name: null,
    module_path: '订单 / 订单列表',
    atom_version_id: null,
    semver: null,
    derived_variant_id: null,
    variant_config: {},
    status: 'included',
    priority: 'P1',
    role: null,
    terminal: 'PC 管理后台',
    project_rules: [],
    customer_scope: [],
    exclusions: [],
    estimate: {},
    estimate_total: 0,
    auto_added: false,
    source: 'test',
    ...overrides,
  }
}

function project(
  id: string,
  requirements: ProjectRequirement[],
): ProjectDetail {
  return {
    id,
    initial_brief: null,
    revision: 1,
    revision_locked: false,
    approved_hash: null,
    can_confirm_questions: false,
    code: id.toUpperCase(),
    name: `项目 ${id}`,
    customer_id: null,
    customer_name: null,
    industry: null,
    region: null,
    stage: 'draft',
    department: null,
    created_by: null,
    owner_id: null,
    owner_name: null,
    business_date: null,
    source_dir: null,
    status: 'draft',
    updated_at: null,
    requirements,
    requirement_count: requirements.length,
    included_count: requirements.filter((item) => item.status === 'included')
      .length,
    totals: {},
    total_hours: 0,
  }
}

const customPage: CustomPageDraft = {
  id: 'custom-help',
  name: '帮助中心',
  channel: 'mobile',
  module: '服务',
}

test('同一页内的同名功能保留各自的需求 ID，同名页面按模块区分', () => {
  const { uiPages } = deriveProjectPages(
    project('p1', [
      requirement('r1', '查看订单'),
      requirement('r2', '查看订单'),
      requirement('r3', '筛选订单'),
      requirement('r4', '查看订单', { module_path: '客户 / 订单列表' }),
    ]),
  )
  assert.equal(uiPages.length, 2)
  assert.deepEqual(
    uiPages.map((page) => [page.module, page.name, page.requirementIds]),
    [
      ['订单', '订单列表', ['r1', 'r2', 'r3']],
      ['客户', '订单列表', ['r4']],
    ],
  )
})

test('排除项退出页面和后台清单，纳入的纯后台能力单列', () => {
  const { uiPages, backendOnlyRequirements } = deriveProjectPages(
    project('p2', [
      requirement('ui', '查看订单'),
      requirement('excluded-ui', '筛选订单', { status: 'excluded' }),
      requirement('backend', '订单定时同步'),
      requirement('excluded-backend', '支付回调', { status: 'excluded' }),
    ]),
  )
  assert.deepEqual(
    uiPages.map((page) => page.requirementIds),
    [['ui']],
  )
  assert.deepEqual(
    backendOnlyRequirements.map((req) => req.id),
    ['backend'],
  )
})

test('手工空页和跳过画图的页面仍计入页数', () => {
  const current = project('p3', [requirement('r1', '查看订单')])
  const state = { customPages: [customPage], excludedPageIds: [] as string[] }
  const initial = deriveProjectPages(current, state).uiPages
  const { uiPages } = deriveProjectPages(current, {
    ...state,
    excludedPageIds: initial.map((page) => page.id),
  })
  assert.equal(uiPages.length, 2)
  assert.deepEqual(
    uiPages.map((page) => [
      page.pageCode,
      page.name,
      page.requirementIds,
      page.includeInPrototype,
    ]),
    [
      ['M01', '帮助中心', [], false],
      ['A01', '订单列表', ['r1'], false],
    ],
  )
})

test('切换项目只读取该项目保存的手工页面与绘制选择', (t) => {
  const values = new Map<string, string>()
  const original = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: {
      localStorage: {
        getItem: (key: string) => values.get(key) ?? null,
        setItem: (key: string, value: string) => values.set(key, value),
      },
    },
  })
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'window', original)
    else Reflect.deleteProperty(globalThis, 'window')
  })
  const a = project('a', [])
  const b = project('b', [])
  saveStoredPageListState(a.id, {
    customPages: [customPage],
    excludedPageIds: [customPage.id],
  })
  assert.deepEqual(deriveProjectPages(b).uiPages, [])
  saveStoredPageListState(b.id, {
    customPages: [{ ...customPage, name: '服务台' }],
    excludedPageIds: [],
  })
  const projection = (p: ProjectDetail) =>
    deriveProjectPages(p).uiPages.map((row) => [
      row.name,
      row.includeInPrototype,
    ])
  assert.deepEqual(projection(b), [['服务台', true]])
  assert.deepEqual(projection(a), [['帮助中心', false]])
})

test('保存后的功能移动到新页面时，清单按最新模块路径重新归组', () => {
  const a = requirement('a', '查看订单')
  const b = requirement('b', '筛选订单')
  const before = project('p4', [a, b])
  const after = {
    ...before,
    requirements: [a, { ...b, custom_module_path: '订单 / 高级筛选' }],
  }
  const projection = (p: ProjectDetail) =>
    deriveProjectPages(p).uiPages.map((row) => [row.name, row.requirementIds])
  assert.deepEqual(projection(before), [['订单列表', ['a', 'b']]])
  assert.deepEqual(projection(after), [
    ['订单列表', ['a']],
    ['高级筛选', ['b']],
  ])
})

// 两个 PC 同模块页面：查询、导出。页面 ID 若按插入位置生成，会随手工页插入或需求顺序变化而漂移。
const queryRequirement = requirement('q1', '按条件查询订单', {
  module_path: '订单 / 查询',
})
const exportRequirement = requirement('e1', '导出订单列表', {
  module_path: '订单 / 导出',
})

function selectionOf(pages: ReturnType<typeof deriveProjectPages>['uiPages']) {
  return pages.map((page) => [page.name, page.includeInPrototype])
}

test('跳过绘制后新增手工页，绘制选择仍绑定原页面并用于生成 payload', () => {
  const current = project('stable-custom', [
    queryRequirement,
    exportRequirement,
  ])
  const initialPages = deriveProjectPages(current).uiPages
  const exportPageId = initialPages.find((page) => page.name === '导出')?.id
  assert.ok(exportPageId)

  const excluded = {
    customPages: [] as CustomPageDraft[],
    excludedPageIds: [exportPageId],
  }
  assert.deepEqual(selectionOf(deriveProjectPages(current, excluded).uiPages), [
    ['查询', true],
    ['导出', false],
  ])

  const withCustomPage = {
    customPages: [customPage],
    excludedPageIds: [exportPageId],
  }
  const pages = deriveProjectPages(current, withCustomPage).uiPages
  assert.deepEqual(selectionOf(pages), [
    ['帮助中心', true],
    ['查询', true],
    ['导出', false],
  ])

  const payload = buildGeneratePayloadFromPages(current, pages)
  assert.deepEqual(payload.pageIds, ['M01', 'A01'])
  assert.deepEqual(payload.endpoints, ['mobile', 'admin'])
})

test('需求顺序变化后，绘制选择仍绑定原页面', () => {
  const current = project('stable-order', [queryRequirement, exportRequirement])
  const exportPageId = deriveProjectPages(current).uiPages.find(
    (page) => page.name === '导出',
  )?.id
  assert.ok(exportPageId)

  const reordered = {
    ...current,
    requirements: [exportRequirement, queryRequirement],
  }
  assert.deepEqual(
    selectionOf(
      deriveProjectPages(reordered, {
        customPages: [],
        excludedPageIds: [exportPageId],
      }).uiPages,
    ),
    [
      ['导出', false],
      ['查询', true],
    ],
  )
})

test('删除手工空页后，绘制选择仍绑定原页面', () => {
  const current = project('stable-delete', [
    queryRequirement,
    exportRequirement,
  ])
  const queryPageId = deriveProjectPages(current, {
    customPages: [customPage],
    excludedPageIds: [],
  }).uiPages.find((page) => page.name === '查询')?.id
  assert.ok(queryPageId)

  assert.deepEqual(
    selectionOf(
      deriveProjectPages(current, {
        customPages: [customPage],
        excludedPageIds: [queryPageId],
      }).uiPages,
    ),
    [
      ['帮助中心', true],
      ['查询', false],
      ['导出', true],
    ],
  )

  assert.deepEqual(
    selectionOf(
      deriveProjectPages(current, {
        customPages: [],
        excludedPageIds: [queryPageId],
      }).uiPages,
    ),
    [
      ['查询', false],
      ['导出', true],
    ],
  )
})

test('旧 positional ID 按当前旧布局解析', () => {
  const current = project('legacy-layout', [
    queryRequirement,
    exportRequirement,
  ])
  assert.deepEqual(
    selectionOf(
      deriveProjectPages(current, {
        customPages: [],
        excludedPageIds: ['page_admin_2'],
      }).uiPages,
    ),
    [
      ['查询', true],
      ['导出', false],
    ],
  )
  assert.deepEqual(
    selectionOf(
      deriveProjectPages(current, {
        customPages: [customPage],
        excludedPageIds: ['page_admin_2'],
      }).uiPages,
    ),
    [
      ['帮助中心', true],
      ['查询', false],
      ['导出', true],
    ],
  )
})

test('首次页面规划操作前把旧 positional ID 转为稳定页面 ID', () => {
  const current = project('legacy-convert', [
    queryRequirement,
    exportRequirement,
  ])
  const exportPageId = deriveProjectPages(current).uiPages.find(
    (page) => page.name === '导出',
  )?.id
  assert.ok(exportPageId)

  const normalized = normalizeStoredPageListState(current, {
    customPages: [],
    excludedPageIds: ['page_admin_2'],
  })
  assert.deepEqual(normalized.excludedPageIds, [exportPageId])

  // 模拟「新增手工空页」：先转换、再写入新手工页，导出仍保持跳过。
  assert.deepEqual(
    selectionOf(
      deriveProjectPages(current, {
        customPages: [customPage],
        excludedPageIds: normalized.excludedPageIds,
      }).uiPages,
    ),
    [
      ['帮助中心', true],
      ['查询', true],
      ['导出', false],
    ],
  )
})

test('普通浏览读取旧 positional ID 不写 localStorage', (t) => {
  const values = new Map<string, string>()
  let writes = 0
  const original = Object.getOwnPropertyDescriptor(globalThis, 'window')
  Object.defineProperty(globalThis, 'window', {
    configurable: true,
    value: {
      localStorage: {
        getItem: (key: string) => values.get(key) ?? null,
        setItem: (key: string, value: string) => {
          writes += 1
          values.set(key, value)
        },
      },
    },
  })
  t.after(() => {
    if (original) Object.defineProperty(globalThis, 'window', original)
    else Reflect.deleteProperty(globalThis, 'window')
  })

  const current = project('legacy-readonly', [
    queryRequirement,
    exportRequirement,
  ])
  saveStoredPageListState(current.id, {
    customPages: [],
    excludedPageIds: ['page_admin_2'],
  })
  writes = 0
  assert.deepEqual(selectionOf(deriveProjectPages(current).uiPages), [
    ['查询', true],
    ['导出', false],
  ])
  assert.equal(writes, 0)
  assert.deepEqual(loadStoredPageListState(current.id).excludedPageIds, [
    'page_admin_2',
  ])
})

test('转换旧 positional ID 时保留稳定页面与自定义页选择', () => {
  const current = project('legacy-keep', [queryRequirement])
  const historicalStableId = 'page_admin::["历史模块","历史页面"]'
  const normalized = normalizeStoredPageListState(current, {
    customPages: [],
    excludedPageIds: [
      'page_admin_2',
      historicalStableId,
      'custom-page-not-in-this-project',
    ],
  })
  assert.deepEqual(normalized.excludedPageIds, [
    historicalStableId,
    'custom-page-not-in-this-project',
  ])
})

test('删除自定义页面只清掉它自己的改端与跳过记录，人工改层与改页面必须保留', () => {
  const before = {
    ...emptyPageListState(),
    customPages: [customPage],
    excludedPageIds: [customPage.id, 'page::["订单","订单列表"]'],
    channelOverrides: {
      [customPage.id]: 'admin',
      '["订单","订单列表"]': 'admin',
    },
    layerOverrides: { r1: 'backend' as const },
    pageOverrides: { r1: '订单详情页' },
  }

  const after = removeCustomPageState(before, customPage.id)

  assert.deepEqual(after.customPages, [])
  assert.deepEqual(after.excludedPageIds, ['page::["订单","订单列表"]'])
  assert.deepEqual(after.channelOverrides, { '["订单","订单列表"]': 'admin' })
  assert.deepEqual(
    after.layerOverrides,
    { r1: 'backend' },
    '删除页面不能把人工改层一起清零',
  )
  assert.deepEqual(
    after.pageOverrides,
    { r1: '订单详情页' },
    '删除页面不能把人工改页面一起清零',
  )
  assert.deepEqual(
    before.layerOverrides,
    { r1: 'backend' },
    '状态迁移不修改入参',
  )
})

test('人工改层与改页面可写入也可撤销，且不修改入参', () => {
  const base = emptyPageListState()

  const layered = setFeatureLayerState(base, 'r1', 'backend')
  assert.deepEqual(layered.layerOverrides, { r1: 'backend' })

  const paged = setFeaturePageState(layered, 'r1', '  订单详情页  ')
  assert.deepEqual(paged.pageOverrides, { r1: '订单详情页' })

  const cleared = setFeaturePageState(paged, 'r1', '   ')
  assert.deepEqual(cleared.pageOverrides, {}, '空串撤销纠偏')
  assert.deepEqual(cleared.layerOverrides, { r1: 'backend' })

  assert.deepEqual(base.layerOverrides, {})
  assert.deepEqual(base.pageOverrides, {})
})

test('按页面清单生成载荷支持拼入本次附加要求，空白时不拼接', () => {
  const p = project('p-extra', [requirement('r1', '订单审批')])
  const { uiPages } = deriveProjectPages(p)

  const withoutExtra = buildGeneratePayloadFromPages(p, uiPages, '   \n ')
  assert.equal(withoutExtra.prompt.includes('本次生成附加要求'), false)

  const withExtra = buildGeneratePayloadFromPages(
    p,
    uiPages,
    '顶部增加预警 KPI 卡片并采用深色导航栏',
  )
  assert.match(withExtra.prompt, /本次生成附加要求：/)
  assert.match(withExtra.prompt, /顶部增加预警 KPI 卡片并采用深色导航栏/)
})
