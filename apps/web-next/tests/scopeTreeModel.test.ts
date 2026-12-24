import assert from 'node:assert/strict'
import test from 'node:test'
import type {
  AssemblyCandidate,
  ProjectDetail,
  ProjectRequirement,
} from '../src/api/client.ts'
import {
  deriveProjectPages,
  emptyPageListState,
  type StoredPageListState,
} from '../src/pages/projects/pageListModel.ts'
import {
  buildScopeTree,
  collectScopeFeatures,
  countIncludedPrototypePages,
  filterScopeTree,
  hasActiveScopeFilters,
  type ScopeNode,
} from '../src/pages/projects/scopeTreeModel.ts'

const DUAL_ENDPOINTS = ['PC Web 管理后台', '微信小程序']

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
    atom_version_id: null,
    derived_variant_id: null,
    origin: 'standard',
    estimate_total: 0,
    layer: null,
    page_name: null,
    backend_dependencies: null,
    ...over,
  } as ProjectRequirement
}

function candidate(
  id: string,
  config: Record<string, unknown>,
  over: Partial<AssemblyCandidate> = {},
): AssemblyCandidate {
  return {
    id,
    run_id: 'run_1',
    template_id: null,
    template_code: null,
    template_name: null,
    atom_id: null,
    atom_code: null,
    atom_name: null,
    atom_version_id: null,
    semver: null,
    module_id: null,
    object_type: null,
    object_label: null,
    proposed_config: config,
    missing_slots: [],
    reasons: [],
    confidence: 0.9,
    score: 0.9,
    status: 'pending',
    review_note: null,
    created_at: null,
    estimate_total: 0,
    ...over,
  } as AssemblyCandidate
}

function project(
  requirements: ProjectRequirement[],
  endpoints: string[] = DUAL_ENDPOINTS,
): ProjectDetail {
  return {
    id: 'prj_test',
    name: '测试项目',
    endpoints,
    requirements,
    requirement_count: requirements.length,
  } as ProjectDetail
}

function pagesOf(nodes: readonly ScopeNode[]): ScopeNode[] {
  const result: ScopeNode[] = []
  const walk = (list: readonly ScopeNode[]) => {
    for (const node of list) {
      if (node.kind === 'page') result.push(node)
      if (node.children) walk(node.children)
    }
  }
  walk(nodes)
  return result
}

function backendNodesOf(nodes: readonly ScopeNode[]): ScopeNode[] {
  const result: ScopeNode[] = []
  const walk = (list: readonly ScopeNode[]) => {
    for (const node of list) {
      if (node.kind === 'backend') result.push(node)
      if (node.children) walk(node.children)
    }
  }
  walk(nodes)
  return result
}

function rowByName(nodes: readonly ScopeNode[], name: string) {
  return collectScopeFeatures(nodes).find((row) => row.name === name)
}

function state(over: Partial<StoredPageListState> = {}): StoredPageListState {
  return { ...emptyPageListState(), ...over }
}

test('树按端 → 模块 → 页面 → 功能分层，页面编号与 ID 与页面清单完全一致', () => {
  const p = project([
    req({
      id: 'r1',
      name: '医保办事指南展示',
      custom_module_path: '医保便民查询 / 办事指南',
      page_name: '办事指南',
      layer: 'frontend',
      estimate_total: 8,
    }),
    req({
      id: 'r2',
      name: '医保药品目录查询',
      custom_module_path: '医保便民查询 / 药品目录',
      page_name: '药品目录',
      layer: 'frontend',
      estimate_total: 4,
    }),
    req({
      id: 'r3',
      name: '内容审核',
      custom_module_path: '内容运营 / 审核台',
      layer: 'frontend',
      estimate_total: 6,
    }),
  ])
  const stored = state({
    customPages: [
      {
        id: 'custom_page_1',
        name: '空页面',
        channel: 'admin',
        module: '内容运营',
      },
    ],
  })
  const { nodes, totals } = buildScopeTree({ project: p, stored })

  assert.deepEqual(
    nodes.map((node) => node.name),
    ['移动端 / 小程序', 'PC 管理后台'],
    '端顺序固定为移动端、PC 后台、大屏',
  )
  const mobile = nodes[0]
  assert.equal(mobile.pageCount, 2, '端级页面数要等于其下页面总数')
  assert.equal(mobile.featureCount, 2)
  assert.equal(
    filterScopeTree(nodes, { status: 'confirmed' })[0].pageCount,
    2,
    '筛选后端级页面数仍要正确',
  )
  assert.equal(mobile.children?.[0].name, '医保便民查询')
  assert.deepEqual(
    mobile.children?.[0].children?.map((node) => node.name),
    ['办事指南', '药品目录'],
  )
  assert.equal(
    mobile.children?.[0].children?.[0].children?.[0].name,
    '医保办事指南展示',
  )

  const { uiPages } = deriveProjectPages(p, stored)
  const shape = (list: Array<Record<string, unknown>>) =>
    [...list].sort((a, b) => String(a.id).localeCompare(String(b.id)))
  const treePages = shape(
    pagesOf(nodes).map((node) => ({
      id: node.page?.id,
      pageCode: node.page?.pageCode,
      name: node.page?.name,
      module: node.page?.moduleName,
      channel: node.page?.channel,
    })) as Array<Record<string, unknown>>,
  )
  assert.deepEqual(
    treePages,
    shape(
      uiPages.map((page) => ({
        id: page.id,
        pageCode: page.pageCode,
        name: page.name,
        module: page.module,
        channel: page.channel,
      })) as Array<Record<string, unknown>>,
    ),
    '统一树的页面身份与编号必须与页面清单一致，否则原型生成会串页',
  )
  assert.equal(totals.pages, 4)
  assert.equal(totals.features, 3)
  assert.equal(totals.hours, 18)
  assert.equal(totals.drafts, 0)
})

test('纯后端功能落在模块「后端能力」节点，不占页面；人工纠偏可改层', () => {
  const p = project([
    req({
      id: 'r1',
      name: '订单列表',
      custom_module_path: '订单 / 订单列表',
      layer: 'frontend',
    }),
    req({
      id: 'r2',
      name: '微信支付回调对账',
      custom_module_path: '订单 / 支付',
      layer: 'backend',
    }),
  ])
  const { nodes, totals } = buildScopeTree({ project: p, stored: state() })
  const backendNodes = backendNodesOf(nodes)
  assert.equal(backendNodes.length, 1)
  assert.equal(backendNodes[0].name, '后端能力')
  assert.equal(backendNodes[0].channel, undefined, '后端能力跨端，不归属任何端')
  assert.equal(nodes[nodes.length - 1].kind, 'backend', '后端能力排在端之后')
  assert.equal(backendNodes[0].children?.[0].name, '订单')
  assert.equal(
    backendNodes[0].children?.[0].children?.[0].name,
    '微信支付回调对账',
  )
  assert.equal(totals.backendFeatures, 1)
  assert.equal(pagesOf(nodes).length, 1, '纯后端功能不能生成页面')

  const corrected = buildScopeTree({
    project: p,
    stored: state({ layerOverrides: { r1: 'backend' } }),
  })
  assert.equal(pagesOf(corrected.nodes).length, 0)
  assert.equal(
    rowByName(corrected.nodes, '订单列表')?.layerSource,
    'manual',
    '人工纠偏优先于 AI 判定',
  )
  assert.equal(
    backendNodesOf(corrected.nodes)[0].featureCount,
    2,
    '被纠偏成后端的功能也要进后端能力节点',
  )
})

test('AI 给的页面名优先于模块路径第二段', () => {
  const p = project([
    req({
      id: 'r1',
      name: '订单详情',
      custom_module_path: '订单 / 订单列表',
      page_name: '订单详情页',
      layer: 'frontend',
    }),
  ])
  const { nodes } = buildScopeTree({ project: p, stored: state() })
  assert.equal(pagesOf(nodes)[0].name, '订单详情页')
})

test('草稿候选进树并标待确认，端 / 层 / 页面取候选配置', () => {
  const p = project([
    req({
      id: 'r1',
      name: '订单列表',
      custom_module_path: '订单 / 订单列表',
      layer: 'frontend',
    }),
  ])
  const { nodes, totals } = buildScopeTree({
    project: p,
    pendingCandidates: [
      candidate('c1', {
        name: '购物车',
        module_path: '商城 / 购物车',
        page_name: '购物车',
        terminal: '微信小程序',
        layer: 'frontend',
        backend_dependencies: ['库存扣减'],
      }),
    ],
    stored: state(),
  })
  const draft = rowByName(nodes, '购物车')
  assert.equal(draft?.status, 'draft')
  assert.equal(draft?.layer, 'frontend')
  assert.equal(draft?.layerSource, 'ai')
  assert.deepEqual(draft?.backendDependencies, ['库存扣减'])
  assert.equal(totals.drafts, 1)
  const cartPage = pagesOf(nodes).find((node) => node.name === '购物车')
  assert.equal(cartPage?.page?.channel, 'mobile')
})

test('对客演示构树：候选草稿与未纳入需求都不进清单', () => {
  const p = project([
    req({
      id: 'r1',
      name: '正式功能',
      custom_module_path: '订单 / 列表',
      page_name: '列表',
      layer: 'frontend',
    }),
    req({
      id: 'r2',
      name: '草稿功能',
      status: 'draft',
      custom_module_path: '订单 / 列表',
      page_name: '列表',
      layer: 'frontend',
    }),
  ])
  const pending = [
    candidate('c1', {
      name: '候选功能',
      module_path: '商城 / 购物车',
      page_name: '购物车',
      terminal: '微信小程序',
      layer: 'frontend',
    }),
  ]
  const internal = buildScopeTree({
    project: p,
    pendingCandidates: pending,
    stored: state(),
  })
  const demo = buildScopeTree({
    project: p,
    pendingCandidates: pending,
    stored: state(),
    demoMode: true,
  })
  const internalNames = collectScopeFeatures(internal.nodes).map(
    (row) => row.name,
  )
  assert.ok(internalNames.includes('正式功能'))
  assert.ok(internalNames.includes('候选功能'))
  assert.ok(!internalNames.includes('草稿功能'))
  assert.equal(internal.totals.drafts, 1)

  assert.deepEqual(
    collectScopeFeatures(demo.nodes).map((row) => row.name),
    ['正式功能'],
  )
  assert.equal(demo.totals.drafts, 0, '演示态待确认计数必须归零')
})

test('事故回归：端为空的需求按项目业务端 + 语义兜底，不能全掉进 PC 后台', () => {
  const p = project([
    req({
      id: 'r1',
      name: '医保办事指南展示',
      custom_module_path: '医保查询 / 指南',
    }),
    req({ id: 'r2', name: '内容审核', custom_module_path: '内容运营 / 审核' }),
  ])
  const { nodes } = buildScopeTree({ project: p, stored: state() })
  const channelOf = (name: string) =>
    pagesOf(nodes).find((node) =>
      node.children?.some((child) => child.name === name),
    )?.page?.channel
  assert.equal(channelOf('医保办事指南展示'), 'mobile')
  assert.equal(channelOf('内容审核'), 'admin')
})

test('前后端闭环：页面聚合后端依赖，后端能力标记被哪些页面调用，缺口可见', () => {
  const p = project([
    req({
      id: 'r1',
      name: '提交订单',
      custom_module_path: '订单 / 确认订单',
      page_name: '确认订单',
      layer: 'both',
      backend_dependencies: ['库存扣减', '微信支付回调'],
    }),
    req({
      id: 'r2',
      name: '库存扣减',
      custom_module_path: '订单 / 支付',
      layer: 'backend',
    }),
    req({
      id: 'r3',
      name: '微信支付回调',
      custom_module_path: '订单 / 支付',
      layer: 'backend',
    }),
  ])
  const { nodes } = buildScopeTree({ project: p, stored: state() })
  const page = pagesOf(nodes)[0]
  assert.deepEqual(page.page?.backendDependencies, ['库存扣减', '微信支付回调'])
  assert.deepEqual(page.page?.unresolvedBackendDependencies, [])
  assert.deepEqual(rowByName(nodes, '库存扣减')?.referencedByPages, [
    '确认订单',
  ])
  assert.deepEqual(rowByName(nodes, '库存扣减')?.referencedByChannels, [
    'admin',
  ])
  assert.deepEqual(rowByName(nodes, '微信支付回调')?.referencedByPages, [
    '确认订单',
  ])

  const gap = buildScopeTree({
    project: p,
    stored: state({ layerOverrides: { r3: 'frontend' } }),
  })
  assert.deepEqual(
    pagesOf(gap.nodes).find((node) => node.name === '确认订单')?.page
      ?.unresolvedBackendDependencies,
    ['微信支付回调'],
    '后端能力被改走或删除后，页面上的闭环缺口必须暴露出来',
  )
})

test('跳过画图与人工改端在树上生效，且改端不丢跳过选择', () => {
  const p = project([
    req({
      id: 'r1',
      name: '医保办事指南展示',
      custom_module_path: '医保查询 / 指南',
    }),
  ])
  const base = buildScopeTree({ project: p, stored: state() })
  const page = pagesOf(base.nodes)[0]
  assert.equal(page.page?.channel, 'mobile')
  assert.equal(page.page?.includeInPrototype, true)
  assert.equal(countIncludedPrototypePages(base.nodes), 1)

  const overridden = buildScopeTree({
    project: p,
    stored: state({
      channelOverrides: { [page.page!.identityKey]: 'admin' },
      excludedPageIds: [page.page!.id],
    }),
  })
  const moved = pagesOf(overridden.nodes)[0]
  assert.equal(moved.page?.channel, 'admin')
  assert.equal(moved.page?.isChannelOverridden, true)
  assert.equal(moved.page?.id, page.page?.id, '改端不改变页面 ID')
  assert.equal(moved.page?.includeInPrototype, false, '改端后跳过选择仍生效')
  assert.equal(
    countIncludedPrototypePages(overridden.nodes),
    0,
    '生成原型按钮按纳入绘制的页面数判断可用性',
  )
})

test('人工改所属页面把功能搬到目标页面', () => {
  const p = project([
    req({
      id: 'r1',
      name: '订单详情',
      custom_module_path: '订单 / 订单列表',
      layer: 'frontend',
    }),
  ])
  const { nodes } = buildScopeTree({
    project: p,
    stored: state({ pageOverrides: { r1: '订单详情页' } }),
  })
  assert.equal(pagesOf(nodes)[0].name, '订单详情页')
})

test('筛选：关键词命中页面名与后端依赖名，状态 / 来源 / 端 / 层可组合，筛选后重算数量', () => {
  const p = project([
    req({
      id: 'r1',
      name: '提交订单',
      custom_module_path: '订单 / 确认订单',
      page_name: '确认订单',
      layer: 'both',
      backend_dependencies: ['库存扣减'],
      estimate_total: 10,
      origin: 'greenfield',
    }),
    req({
      id: 'r2',
      name: '库存扣减',
      custom_module_path: '订单 / 支付',
      layer: 'backend',
      estimate_total: 5,
      atom_version_id: 'av_1',
      origin: 'standard',
    }),
    req({
      id: 'r3',
      name: '内容审核',
      custom_module_path: '内容运营 / 审核',
      layer: 'frontend',
      estimate_total: 3,
      atom_version_id: 'av_1',
      origin: 'standard',
    }),
  ])
  const { nodes } = buildScopeTree({
    project: p,
    pendingCandidates: [
      candidate(
        'c1',
        {
          name: '购物车',
          module_path: '商城 / 购物车',
          terminal: '微信小程序',
          layer: 'frontend',
        },
        { atom_id: 'atom_1', origin: 'standard' },
      ),
    ],
    stored: state(),
  })

  assert.equal(hasActiveScopeFilters({}), false)
  assert.equal(hasActiveScopeFilters({ keyword: '订单' }), true)

  const byPageName = filterScopeTree(nodes, { keyword: '确认订单' })
  assert.deepEqual(
    collectScopeFeatures(byPageName).map((row) => row.name),
    ['提交订单'],
    '搜页面名要能捞出该页功能',
  )

  const byBackendDep = filterScopeTree(nodes, { keyword: '库存扣减' })
  assert.deepEqual(
    collectScopeFeatures(byBackendDep)
      .map((row) => row.name)
      .sort(),
    ['库存扣减', '提交订单'],
    '搜后端能力名要能同时捞出后端功能与依赖它的页面功能',
  )

  const draftsOnly = filterScopeTree(nodes, { status: 'draft' })
  assert.deepEqual(
    collectScopeFeatures(draftsOnly).map((row) => row.name),
    ['购物车'],
  )
  assert.equal(draftsOnly[0].hours, 0)
  assert.equal(draftsOnly[0].featureCount, 1)

  const greenfieldOnly = filterScopeTree(nodes, { origin: 'greenfield' })
  assert.deepEqual(
    collectScopeFeatures(greenfieldOnly).map((row) => row.name),
    ['提交订单'],
  )

  const backendOnly = filterScopeTree(nodes, { layer: 'backend' })
  assert.deepEqual(
    collectScopeFeatures(backendOnly).map((row) => row.name),
    ['库存扣减'],
  )
  assert.equal(backendOnly[0].hours, 5, '筛选后工时按保留下来的行重算')

  const mobileOnly = filterScopeTree(nodes, { channel: 'mobile' })
  assert.deepEqual(
    mobileOnly.map((node) => node.name),
    ['移动端 / 小程序'],
    '按端筛选时只保留该端页面与该端页面调用到的后端能力',
  )
  assert.deepEqual(
    collectScopeFeatures(mobileOnly).map((row) => row.name),
    ['购物车'],
  )

  const adminOnly = filterScopeTree(nodes, { channel: 'admin' })
  assert.deepEqual(
    collectScopeFeatures(adminOnly)
      .map((row) => row.name)
      .sort(),
    ['内容审核', '库存扣减', '提交订单'],
    'PC 后台页面调用到的后端能力要跟着出现',
  )

  const nothing = filterScopeTree(nodes, { keyword: '不存在的功能' })
  assert.deepEqual(nothing, [])
})

test('无筛选时保留空自定义页；筛选态下隐藏没有功能的页面', () => {
  const p = project([
    req({
      id: 'r1',
      name: '订单列表',
      custom_module_path: '订单 / 订单列表',
      layer: 'frontend',
    }),
  ])
  const stored = state({
    customPages: [
      {
        id: 'custom_page_1',
        name: '空页面',
        channel: 'admin',
        module: '内容运营',
      },
    ],
  })
  const { nodes } = buildScopeTree({ project: p, stored })
  assert.equal(pagesOf(nodes).length, 2)
  assert.equal(
    pagesOf(filterScopeTree(nodes, { status: 'confirmed' })).length,
    1,
    '筛选态下空自定义页隐藏',
  )
})
