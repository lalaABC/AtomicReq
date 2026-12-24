import assert from 'node:assert/strict'
import test from 'node:test'
import type { ProjectDetail } from '../src/api/client.ts'
import {
  emptyPageListState,
  pageIdentityKey,
} from '../src/pages/projects/pageListModel.ts'
import { buildUnifiedMindmapMarkdown } from '../src/pages/projects/scopeMindmapModel.ts'
import { buildScopeTree } from '../src/pages/projects/scopeTreeModel.ts'

function sampleProject(): ProjectDetail {
  return {
    id: 'p1',
    initial_brief: null,
    revision: 1,
    revision_locked: false,
    approved_hash: null,
    approved_review_id: null,
    can_confirm_questions: true,
    code: 'PRJ-001',
    name: '智慧园区升级',
    customer_id: null,
    customer_name: null,
    industry: null,
    endpoints: ['miniapp', 'web'],
    tech_stack: [],
    region: null,
    stage: 'draft',
    department: null,
    created_by: null,
    owner_id: null,
    owner_name: null,
    business_date: null,
    source_dir: null,
    status: 'active',
    updated_at: null,
    requirement_count: 3,
    included_count: 3,
    totals: {},
    total_hours: 30,
    requirements: [
      {
        id: 'r1',
        code: 'REQ-001',
        name: '扫码提交预约',
        atom_id: null,
        atom_code: null,
        atom_name: null,
        module_path: '访客管理 / 预约申请区',
        atom_version_id: null,
        semver: null,
        origin: 'greenfield',
        status: 'included',
        priority: 'P0',
        role: null,
        terminal: 'miniapp',
        project_rules: [],
        customer_scope: [],
        customer_name: '扫码提交预约',
        exclusions: [],
        estimate: {},
        estimate_total: 8,
        auto_added: false,
        source: 'manual',
        layer: 'frontend',
        page_name: '预约申请页',
      },
      {
        id: 'r2',
        code: 'REQ-002',
        name: '访客审批工作台',
        atom_id: null,
        atom_code: null,
        atom_name: null,
        module_path: '核心业务模块',
        atom_version_id: null,
        semver: null,
        origin: 'greenfield',
        status: 'included',
        priority: 'P1',
        role: null,
        terminal: 'web',
        project_rules: [],
        customer_scope: [],
        customer_name: '访客审批工作台',
        exclusions: [],
        estimate: {},
        estimate_total: 10,
        auto_added: false,
        source: 'manual',
        layer: 'frontend',
        page_name: '预约审批台',
      },
      {
        id: 'r3',
        code: 'REQ-003',
        name: '黑名单实时拦截校验',
        atom_id: null,
        atom_code: null,
        atom_name: null,
        module_path: '访客管理',
        atom_version_id: null,
        semver: null,
        origin: 'greenfield',
        status: 'included',
        priority: 'P0',
        role: null,
        terminal: null,
        project_rules: [],
        customer_scope: [],
        customer_name: '黑名单实时拦截校验',
        exclusions: [],
        estimate: {},
        estimate_total: 12,
        auto_added: false,
        source: 'manual',
        layer: 'backend',
        page_name: null,
      },
    ],
  }
}

test('按页面组织模式（默认）严格对齐「端 → 一级(页面/后端) → 二级(功能块) → 三级(功能)」且包含自定义空页', () => {
  const project = sampleProject()
  const stored = emptyPageListState()
  stored.customPages.push({
    id: 'custom_p9',
    name: '访客电子通行证',
    channel: 'mobile',
    module: '核心业务模块',
  })

  const tree = buildScopeTree({ project, stored })
  const { markdown, metaById } = buildUnifiedMindmapMarkdown({
    projectName: project.name,
    nodes: tree.nodes,
    totalFeaturesCount: tree.totals.features,
    mode: 'page',
  })

  assert.equal(markdown.includes('未指定端'), false)
  // 移动端有「预约申请页」（含二级功能块「预约申请区」）和空页面「访客电子通行证」
  assert.match(markdown, /^## 移动端 \/ 小程序（1 项）/m)
  assert.match(markdown, /^### 预约申请页（1 项）/m)
  assert.match(markdown, /^- 预约申请区（1 项）/m)
  assert.match(markdown, /^ {2}- \*\*扫码提交预约\*\*/m)
  assert.match(markdown, /^### 访客电子通行证（0 项）/m)

  // PC 后台「预约审批台」无拆块（核心业务模块 / —），功能直接挂页面下，不产生多余的「—」节点
  assert.match(markdown, /^## PC 管理后台（1 项）/m)
  assert.match(markdown, /^### 预约审批台（1 项）/m)
  assert.match(markdown, /^- \*\*访客审批工作台\*\*/m)
  assert.equal(markdown.includes('- —'), false)

  // 后端能力下展示后端模块及功能
  assert.match(markdown, /^## 后端能力（1 项）/m)
  assert.match(markdown, /^### 访客管理（1 项）/m)
  assert.match(markdown, /^- \*\*黑名单实时拦截校验\*\*/m)

  const mobilePageId = `ch:mobile::page:${pageIdentityKey('访客管理', '预约申请页')}`
  const mobilePageMeta = metaById.get(mobilePageId)
  assert.equal(mobilePageMeta?.kind, 'page')
  assert.equal(mobilePageMeta?.canRename, true)
  assert.deepEqual(
    mobilePageMeta?.affectedRequirements.map((r) => r.id),
    ['r1'],
  )

  const emptyPageMeta = metaById.get('ch:mobile::page:custom_p9')
  assert.equal(emptyPageMeta?.kind, 'page')
  assert.equal(emptyPageMeta?.pageInfo?.isCustom, true)
})

test('按业务模块模式聚合同模块页面并收敛模块下后端能力', () => {
  const project = sampleProject()
  const tree = buildScopeTree({ project })
  const { markdown, metaById } = buildUnifiedMindmapMarkdown({
    projectName: project.name,
    nodes: tree.nodes,
    totalFeaturesCount: tree.totals.features,
    mode: 'module',
  })

  assert.match(markdown, /^## 访客管理（2 项）/m)
  assert.match(markdown, /^- 预约申请页（1 项）/m)
  assert.match(markdown, /^- 后端能力（1 项）/m)

  const modMeta = metaById.get('mod:访客管理')
  assert.equal(modMeta?.kind, 'module')
  assert.equal(modMeta?.affectedRequirements.length, 2)
})
