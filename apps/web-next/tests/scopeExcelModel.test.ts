import assert from 'node:assert/strict'
import test from 'node:test'
import {
  buildExcelScopeRows,
  formatModulePath,
  replaceModuleL1Path,
  replaceModuleL2Block,
  resolveSecondaryBlock,
  scaleEstimateToHours,
  splitModuleHierarchy,
} from '../src/pages/projects/scopeExcelModel.ts'
import type { ScopeNode } from '../src/pages/projects/scopeTreeModel.ts'

test('模块路径拆分与二级功能块替换不会污染一级业务模块', () => {
  assert.deepEqual(splitModuleHierarchy('交易中心 / 订单管理'), {
    l1: '交易中心',
    l2: '订单管理',
  })
  assert.deepEqual(splitModuleHierarchy('账号体系'), {
    l1: '账号体系',
    l2: '—',
  })
  assert.deepEqual(splitModuleHierarchy(null), {
    l1: '未归类模块',
    l2: '—',
  })
  assert.equal(formatModulePath('交易中心', '订单管理'), '交易中心 / 订单管理')
  assert.equal(formatModulePath('账号体系', '—'), '账号体系')
  assert.equal(
    replaceModuleL1Path('交易中心 / 订单管理', '履约中心'),
    '履约中心 / 订单管理',
  )
  assert.equal(
    replaceModuleL2Block('访客管理 / 预约通行', '访客预约页', '扫码核验'),
    '访客管理 / 扫码核验',
  )
  assert.equal(replaceModuleL2Block('访客管理', '访客预约页', '—'), '访客管理')
  assert.equal(
    resolveSecondaryBlock('访客管理 / 预约通行', '访客预约页', false),
    '预约通行',
  )
  assert.equal(resolveSecondaryBlock('核心业务模块', '访客预约页', false), '—')
})

test('buildExcelScopeRows 按「端 → 一级(页面/后端) → 二级(功能块) → 三级(功能)」组织并保留自定义空页面与后端能力', () => {
  const mkFeature = (
    id: string,
    name: string,
    modulePath: string,
  ): ScopeNode => ({
    id,
    kind: 'feature',
    name,
    hours: 8,
    featureCount: 1,
    pageCount: 0,
    feature: {
      rowId: id,
      status: 'confirmed',
      name,
      code: id,
      layer: 'frontend',
      layerSource: 'ai',
      hours: 8,
      originKey: 'standard',
      backendDependencies: [],
      missingSlots: [],
      referencedByPages: [],
      referencedByChannels: [],
      requirement: {
        id,
        code: id,
        name,
        atom_id: null,
        atom_code: null,
        atom_name: null,
        module_path: modulePath,
        atom_version_id: null,
        semver: null,
        origin: 'standard',
        status: 'included',
        priority: 'P1',
        role: null,
        terminal: null,
        project_rules: [],
        customer_scope: [],
        customer_name: name,
        exclusions: [],
        estimate: {},
        estimate_total: 8,
        auto_added: false,
        source: 'manual',
      },
    },
  })

  const nodes: ScopeNode[] = [
    {
      id: 'ch-mobile',
      kind: 'channel',
      name: '移动端 / 小程序',
      channel: 'mobile',
      hours: 16,
      featureCount: 2,
      pageCount: 2,
      children: [
        {
          id: 'm1',
          kind: 'module',
          name: '内容导览',
          moduleName: '内容导览',
          hours: 16,
          featureCount: 2,
          pageCount: 2,
          children: [
            {
              id: 'p1',
              kind: 'page',
              name: '首页',
              hours: 16,
              featureCount: 2,
              pageCount: 1,
              page: {
                id: 'p1',
                identityKey: '内容导览||首页',
                pageCode: 'M01',
                name: '首页',
                moduleName: '内容导览',
                channel: 'mobile',
                includeInPrototype: true,
                isCustom: false,
                isChannelOverridden: false,
                backendDependencies: [],
                unresolvedBackendDependencies: [],
              },
              children: [
                mkFeature('f1', '自动轮播', '内容导览 / 轮播图'),
                mkFeature('f2', '点击跳转', '内容导览 / 轮播图'),
              ],
            },
            {
              id: 'p_empty',
              kind: 'page',
              name: '访客通行证',
              hours: 0,
              featureCount: 0,
              pageCount: 1,
              page: {
                id: 'custom_page_1',
                identityKey: 'custom_page_1',
                pageCode: 'M02',
                name: '访客通行证',
                moduleName: '核心业务模块',
                channel: 'mobile',
                includeInPrototype: true,
                isCustom: true,
                isChannelOverridden: false,
                backendDependencies: [],
                unresolvedBackendDependencies: [],
              },
              children: [],
            },
          ],
        },
      ],
    },
    {
      id: 'backend-top',
      kind: 'backend',
      name: '后端能力',
      hours: 16,
      featureCount: 2,
      pageCount: 0,
      children: [
        {
          id: 'm-pay',
          kind: 'module',
          name: '支付交易',
          moduleName: '支付交易',
          hours: 16,
          featureCount: 2,
          pageCount: 0,
          children: [
            mkFeature('f3', '微信支付回调', '支付交易'),
            mkFeature('f4', '退款对账', '支付交易'),
          ],
        },
      ],
    },
  ]

  const rows = buildExcelScopeRows(nodes)
  assert.equal(rows.length, 5)
  assert.equal(rows[0].l1, '首页')
  assert.equal(rows[0].l2, '轮播图')
  assert.equal(rows[0].channelSpan, 3)
  assert.equal(rows[0].l1Span, 2)
  assert.equal(rows[0].l2Span, 2)

  assert.equal(rows[2].isEmptyPage, true)
  assert.equal(rows[2].l1, '访客通行证')
  assert.equal(rows[2].l2, '—')
  assert.equal(rows[2].l1Span, 1)

  assert.equal(rows[3].channel, 'backend')
  assert.equal(rows[3].isBackend, true)
  assert.equal(rows[3].l1, '支付交易')
  assert.equal(rows[3].l2, '—')
  assert.equal(rows[3].channelSpan, 2)
  assert.equal(rows[3].l1Span, 2)
})

test('scaleEstimateToHours 按比例缩放且总和精确对齐目标工时', () => {
  const scaled = scaleEstimateToHours(
    { product: 2, design: 2, frontend: 4, backend: 6, test: 2 },
    24,
    'both',
  )
  const total = Object.values(scaled).reduce((acc, v) => acc + v, 0)
  assert.equal(total, 24)
})
