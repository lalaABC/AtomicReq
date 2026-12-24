import type {
  AssemblyCandidate,
  ProjectDetail,
  ProjectRequirement,
} from '../../api/client'
import {
  candidateName,
  candidateOriginKey,
  normalizeScopeName,
} from './agent-panel/scopeIdentity.ts'
import {
  channelLabelOf,
  emptyPageListState,
  type FeatureLayer,
  type PageChannel,
  pageIdentityKey,
  resolveFeatureLayer,
  resolveRequirementChannel,
  type StoredPageListState,
} from './pageListModel.ts'

export type ScopeFeatureRow = {
  rowId: string
  status: 'confirmed' | 'draft'
  name: string
  code: string | null
  layer: FeatureLayer
  layerSource: 'manual' | 'ai' | 'rule'
  hours: number
  originKey: 'standard' | 'variant' | 'greenfield'
  /** 该功能声明依赖的后端能力名称（AI 产出）。 */
  backendDependencies: string[]
  missingSlots: string[]
  /** 引用该后端能力的页面名；前端功能恒为空。 */
  referencedByPages: string[]
  /** 引用该后端能力的页面所在端；按端筛选时用它决定后端能力是否保留。 */
  referencedByChannels: PageChannel[]
  requirement?: ProjectRequirement
  candidate?: AssemblyCandidate
}

export type ScopePageInfo = {
  id: string
  identityKey: string
  pageCode: string
  name: string
  moduleName: string
  channel: PageChannel
  description?: string
  includeInPrototype: boolean
  isCustom: boolean
  isChannelOverridden: boolean
  /** 该页面下功能声明的后端依赖（去重、按出现顺序）。 */
  backendDependencies: string[]
  /** 声明了但清单里找不到对应后端功能的依赖，闭环缺口。 */
  unresolvedBackendDependencies: string[]
}

export type ScopeNode = {
  id: string
  kind: 'channel' | 'module' | 'page' | 'backend' | 'feature'
  name: string
  hours: number
  featureCount: number
  pageCount: number
  channel?: PageChannel
  moduleName?: string
  page?: ScopePageInfo
  feature?: ScopeFeatureRow
  children?: ScopeNode[]
  [key: string]: unknown
}

export type ScopeTreeTotals = {
  hours: number
  features: number
  pages: number
  drafts: number
  backendFeatures: number
}

const CHANNEL_ORDER: readonly PageChannel[] = ['mobile', 'admin', 'screen']
const BACKEND_NODE_NAME = '后端能力'

/** JSON 元组做节点键：名称里的分隔符、引号不会造成串位。 */
function treeId(...parts: string[]): string {
  return JSON.stringify(parts)
}

function configOf(candidate: AssemblyCandidate): Record<string, unknown> {
  return (candidate.proposed_config ?? {}) as Record<string, unknown>
}

function textOf(value: unknown): string {
  return typeof value === 'string' ? value.trim() : ''
}

function moduleParts(rawPath: string): string[] {
  return rawPath
    .split(/[/>]/)
    .map((part) => part.trim())
    .filter(Boolean)
}

function slotKey(moduleName: string, pageName: string): string {
  return `${moduleName.toLowerCase()}||${pageName.toLowerCase()}`
}

function originKeyOfRequirement(
  req: ProjectRequirement,
): 'standard' | 'variant' | 'greenfield' {
  if (req.origin === 'greenfield' || !req.atom_version_id) return 'greenfield'
  if (req.origin === 'variant' || req.derived_variant_id) {
    return 'variant'
  }
  return 'standard'
}

type ResolvedRow = {
  row: ScopeFeatureRow
  channel: PageChannel
  moduleName: string
  pageName: string
}

function requirementRow(
  req: ProjectRequirement,
  project: ProjectDetail,
  state: StoredPageListState,
): ResolvedRow {
  const layerInfo = resolveFeatureLayer(req, state.layerOverrides[req.id])
  const parts = moduleParts(req.custom_module_path || req.module_path || '')
  const moduleName = parts[0] || '核心业务模块'
  const pageName =
    state.pageOverrides[req.id] ||
    (req.page_name || '').trim() ||
    (parts.length >= 2 ? parts[1] : req.name.trim() || '未命名页面')
  return {
    row: {
      rowId: `req:${req.id}`,
      status: 'confirmed',
      name: req.name,
      code: req.code ?? null,
      layer: layerInfo.layer,
      layerSource: layerInfo.source,
      hours: Number(req.estimate_total ?? 0) || 0,
      originKey: originKeyOfRequirement(req),
      backendDependencies: Array.isArray(req.backend_dependencies)
        ? req.backend_dependencies
            .map((item) => String(item).trim())
            .filter(Boolean)
        : [],
      missingSlots: [],
      referencedByPages: [],
      referencedByChannels: [],
      requirement: req,
    },
    // 端归属必须带上项目已声明的业务端：端为空的历史需求靠它 + 语义兜底，
    // 只传需求本身会让所有空端需求重新掉回 PC 后台。
    channel: resolveRequirementChannel(req, project),
    moduleName,
    pageName,
  }
}

function candidateRow(
  cand: AssemblyCandidate,
  project: ProjectDetail,
  state: StoredPageListState,
): ResolvedRow {
  const config = configOf(cand)
  const name = candidateName(cand)
  const layerInfo = resolveFeatureLayer(
    {
      layer: textOf(config.layer),
      name,
      description: textOf(config.description) || textOf(cand.description),
    },
    state.layerOverrides[cand.id],
  )
  const rawPath =
    textOf(config.module_path) ||
    textOf(cand.module_path) ||
    textOf(cand.module_l1)
  const parts = moduleParts(rawPath)
  const moduleName = parts[0] || '核心业务模块'
  const pageName =
    state.pageOverrides[cand.id] ||
    textOf(config.page_name) ||
    (parts.length >= 2 ? parts[1] : name || '未命名页面')
  return {
    row: {
      rowId: `draft:${cand.id}`,
      status: 'draft',
      name,
      code: null,
      layer: layerInfo.layer,
      layerSource: layerInfo.source,
      hours: Number(cand.estimate_total ?? 0) || 0,
      originKey: candidateOriginKey(cand),
      backendDependencies: Array.isArray(config.backend_dependencies)
        ? (config.backend_dependencies as unknown[])
            .map((item) => String(item).trim())
            .filter(Boolean)
        : [],
      missingSlots: cand.missing_slots ?? [],
      referencedByPages: [],
      referencedByChannels: [],
      candidate: cand,
    },
    channel: resolveRequirementChannel(
      {
        terminal: textOf(config.terminal) || null,
        name,
        custom_module_path: rawPath || null,
        module_path: null,
      },
      project,
    ),
    moduleName,
    pageName,
  }
}

type PageSlot = {
  key: string
  channel: PageChannel
  moduleName: string
  pageName: string
  identityKey: string
  id: string
  isCustom: boolean
  isChannelOverridden: boolean
  description?: string
  rows: ScopeFeatureRow[]
  info?: ScopePageInfo
}

type ModuleBucket = {
  pages: PageSlot[]
}

/**
 * 统一方案清单树：端 → 模块 → 页面 → 功能，模块下另有「后端能力」节点。
 *
 * 页面身份与编号必须与 pageListModel.deriveProjectPages 完全一致（同一套
 * identityKey / page::ID / 每端顺序编号），否则清单里看到的页面编号会和生成原型时
 * 用的编号对不上，「跳过/纳入」也会串页。
 */
export function buildScopeTree(input: {
  project: ProjectDetail
  pendingCandidates?: readonly AssemblyCandidate[]
  stored?: StoredPageListState
  /** 对客演示：草稿候选不进树，清单只剩已确认功能。 */
  demoMode?: boolean
}): {
  nodes: ScopeNode[]
  totals: ScopeTreeTotals
} {
  const project = input.project
  const state = input.stored ?? emptyPageListState()
  const pending = input.demoMode ? [] : (input.pendingCandidates ?? [])

  const slots = new Map<string, PageSlot>()
  const slotOrder: PageSlot[] = []
  const backendRows: ResolvedRow[] = []

  // 自定义页面先占位：与 deriveProjectPages 的插入顺序一致，编号才能对齐。
  for (const custom of state.customPages) {
    const overridden = state.channelOverrides[custom.id]
    const moduleName = custom.module || '核心业务模块'
    const key = slotKey(moduleName, custom.name)
    if (slots.has(key)) continue
    const slot: PageSlot = {
      key,
      channel: overridden ?? custom.channel,
      moduleName,
      pageName: custom.name,
      identityKey: custom.id,
      id: custom.id,
      isCustom: true,
      isChannelOverridden: Boolean(overridden),
      description: custom.description,
      rows: [],
    }
    slots.set(key, slot)
    slotOrder.push(slot)
  }

  const rows: ResolvedRow[] = []
  for (const req of project.requirements) {
    if (req.status !== 'included') continue
    rows.push(requirementRow(req, project, state))
  }
  for (const cand of pending) rows.push(candidateRow(cand, project, state))

  for (const item of rows) {
    if (item.row.layer === 'backend') {
      backendRows.push(item)
      continue
    }
    const key = slotKey(item.moduleName, item.pageName)
    let slot = slots.get(key)
    if (!slot) {
      const identityKey = pageIdentityKey(item.moduleName, item.pageName)
      const overridden = state.channelOverrides[identityKey]
      slot = {
        key,
        channel: overridden ?? item.channel,
        moduleName: item.moduleName,
        pageName: item.pageName,
        identityKey,
        id: `page::${identityKey}`,
        isCustom: false,
        isChannelOverridden: Boolean(overridden),
        rows: [],
      }
      slots.set(key, slot)
      slotOrder.push(slot)
    }
    slot.rows.push(item.row)
  }

  // 每端按首次出现顺序编号：M01 / A01 / C01。
  const counters: Record<PageChannel, number> = {
    mobile: 0,
    admin: 0,
    screen: 0,
  }
  const pageCodeBySlot = new Map<PageSlot, string>()
  for (const slot of slotOrder) {
    counters[slot.channel] += 1
    const prefix =
      slot.channel === 'mobile' ? 'M' : slot.channel === 'screen' ? 'C' : 'A'
    pageCodeBySlot.set(
      slot,
      `${prefix}${String(counters[slot.channel]).padStart(2, '0')}`,
    )
  }

  // 前后端闭环：页面声明的后端依赖 → 匹配模块后端能力，并标记被哪些页面调用。
  const backendByName = new Map<string, ScopeFeatureRow[]>()
  for (const item of backendRows) {
    const key = normalizeScopeName(item.row.name)
    if (!key) continue
    const list = backendByName.get(key) ?? []
    list.push(item.row)
    backendByName.set(key, list)
  }
  const resolveBackendRows = (dep: string): ScopeFeatureRow[] => {
    const key = normalizeScopeName(dep)
    if (!key) return []
    const exact = backendByName.get(key)
    if (exact) return exact
    // 容忍「订单支付接口」与「订单支付」这类前后缀差异。
    const fuzzy: ScopeFeatureRow[] = []
    for (const [name, list] of backendByName) {
      if (
        name.length >= 2 &&
        key.length >= 2 &&
        (name.includes(key) || key.includes(name))
      ) {
        fuzzy.push(...list)
      }
    }
    return fuzzy
  }

  const excluded = new Set(state.excludedPageIds)
  const channels = new Map<PageChannel, Map<string, ModuleBucket>>()
  const ensureModule = (channel: PageChannel, moduleName: string) => {
    const modules = channels.get(channel) ?? new Map<string, ModuleBucket>()
    channels.set(channel, modules)
    const bucket: ModuleBucket = modules.get(moduleName) ?? { pages: [] }
    modules.set(moduleName, bucket)
    return bucket
  }

  for (const slot of slotOrder) {
    const declared: string[] = []
    const unresolved: string[] = []
    for (const row of slot.rows) {
      for (const dep of row.backendDependencies) {
        if (!declared.includes(dep)) declared.push(dep)
        const matched = resolveBackendRows(dep)
        if (matched.length === 0) {
          if (!unresolved.includes(dep)) unresolved.push(dep)
          continue
        }
        for (const backendRow of matched) {
          if (!backendRow.referencedByPages.includes(slot.pageName)) {
            backendRow.referencedByPages.push(slot.pageName)
          }
          if (!backendRow.referencedByChannels.includes(slot.channel)) {
            backendRow.referencedByChannels.push(slot.channel)
          }
        }
      }
    }
    const bucket = ensureModule(slot.channel, slot.moduleName)
    bucket.pages.push(slot)
    slot.info = {
      id: slot.id,
      identityKey: slot.identityKey,
      pageCode: pageCodeBySlot.get(slot) ?? '',
      name: slot.pageName,
      moduleName: slot.moduleName,
      channel: slot.channel,
      description: slot.description,
      includeInPrototype: !excluded.has(slot.id),
      isCustom: slot.isCustom,
      isChannelOverridden: slot.isChannelOverridden,
      backendDependencies: declared,
      unresolvedBackendDependencies: unresolved,
    }
  }

  const nodes: ScopeNode[] = []
  let totalHours = 0
  let totalFeatures = 0
  let totalPages = 0
  let totalDrafts = 0
  let totalBackend = 0
  // 后端能力不归属任何端：端是用户界面入口，后端功能跨端复用，
  // 硬塞进某个端会让「移动端 / PC 后台」筛选把后端功能藏起来或错挂。
  const backendModules = new Map<string, ScopeFeatureRow[]>()
  for (const item of backendRows) {
    const list = backendModules.get(item.moduleName) ?? []
    list.push(item.row)
    backendModules.set(item.moduleName, list)
  }

  for (const channel of CHANNEL_ORDER) {
    const modules = channels.get(channel)
    if (!modules || modules.size === 0) continue
    const moduleNodes: ScopeNode[] = []
    let channelHours = 0
    let channelFeatures = 0
    let channelPages = 0

    for (const [moduleName, bucket] of modules) {
      const children: ScopeNode[] = []
      let moduleHours = 0
      let moduleFeatures = 0

      for (const slot of bucket.pages) {
        const page = slot.info
        if (!page) continue
        const pageHours = slot.rows.reduce((sum, row) => sum + row.hours, 0)
        children.push({
          id: treeId('page', channel, moduleName, slot.pageName),
          kind: 'page',
          name: slot.pageName,
          hours: pageHours,
          featureCount: slot.rows.length,
          pageCount: 1,
          channel,
          moduleName,
          page,
          children: slot.rows.map((row) => ({
            id: treeId('feature', row.rowId),
            kind: 'feature' as const,
            name: row.name,
            hours: row.hours,
            featureCount: 1,
            pageCount: 0,
            feature: row,
          })),
        })
        moduleHours += pageHours
        moduleFeatures += slot.rows.length
        channelPages += 1
      }

      channelHours += moduleHours
      channelFeatures += moduleFeatures
      moduleNodes.push({
        id: treeId('module', channel, moduleName),
        kind: 'module',
        name: moduleName,
        hours: moduleHours,
        featureCount: moduleFeatures,
        pageCount: children.filter((node) => node.kind === 'page').length,
        channel,
        moduleName,
        children,
      })
    }

    totalHours += channelHours
    totalFeatures += channelFeatures
    totalPages += channelPages
    nodes.push({
      id: treeId('channel', channel),
      kind: 'channel',
      name: channelLabelOf(channel),
      hours: channelHours,
      featureCount: channelFeatures,
      pageCount: channelPages,
      channel,
      children: moduleNodes,
    })
  }

  if (backendModules.size > 0) {
    const moduleNodes: ScopeNode[] = []
    let backendHours = 0
    let backendFeatures = 0
    for (const [moduleName, list] of backendModules) {
      const hours = list.reduce((sum, row) => sum + row.hours, 0)
      backendHours += hours
      backendFeatures += list.length
      moduleNodes.push({
        id: treeId('backend-module', moduleName),
        kind: 'module',
        name: moduleName,
        hours,
        featureCount: list.length,
        pageCount: 0,
        moduleName,
        children: list.map((row) => ({
          id: treeId('feature', row.rowId),
          kind: 'feature' as const,
          name: row.name,
          hours: row.hours,
          featureCount: 1,
          pageCount: 0,
          feature: row,
        })),
      })
    }
    totalHours += backendHours
    totalFeatures += backendFeatures
    totalBackend = backendFeatures
    nodes.push({
      id: treeId('backend'),
      kind: 'backend',
      name: BACKEND_NODE_NAME,
      hours: backendHours,
      featureCount: backendFeatures,
      pageCount: 0,
      children: moduleNodes,
    })
  }

  for (const item of rows) {
    if (item.row.status === 'draft') totalDrafts += 1
  }

  return {
    nodes,
    totals: {
      hours: totalHours,
      features: totalFeatures,
      pages: totalPages,
      drafts: totalDrafts,
      backendFeatures: totalBackend,
    },
  }
}

/** 树节点里所有功能行，供搜索、筛选与统计使用。 */
export function collectScopeFeatures(
  nodes: readonly ScopeNode[],
): ScopeFeatureRow[] {
  const rows: ScopeFeatureRow[] = []
  const walk = (list: readonly ScopeNode[]) => {
    for (const node of list) {
      if (node.feature) rows.push(node.feature)
      if (node.children) walk(node.children)
    }
  }
  walk(nodes)
  return rows
}

/** 纳入绘制的页面数：生成原型按钮的可用性与提示用。 */
export function countIncludedPrototypePages(
  nodes: readonly ScopeNode[],
): number {
  let count = 0
  const walk = (list: readonly ScopeNode[]) => {
    for (const node of list) {
      if (node.kind === 'page' && node.page?.includeInPrototype) count += 1
      if (node.children) walk(node.children)
    }
  }
  walk(nodes)
  return count
}

export type ScopeTreeFilters = {
  keyword?: string
  status?: 'all' | 'draft' | 'confirmed'
  origin?: 'all' | 'standard' | 'variant' | 'greenfield'
  channel?: 'all' | PageChannel
  layer?: 'all' | FeatureLayer
}

export function hasActiveScopeFilters(filters: ScopeTreeFilters): boolean {
  return Boolean(
    (filters.keyword ?? '').trim() ||
      (filters.status ?? 'all') !== 'all' ||
      (filters.origin ?? 'all') !== 'all' ||
      (filters.channel ?? 'all') !== 'all' ||
      (filters.layer ?? 'all') !== 'all',
  )
}

function matchesRow(
  row: ScopeFeatureRow,
  ctx: { moduleName: string; pageName: string },
  filters: ScopeTreeFilters,
  keyword: string,
): boolean {
  const status = filters.status ?? 'all'
  const origin = filters.origin ?? 'all'
  const layer = filters.layer ?? 'all'
  const channel = filters.channel ?? 'all'
  if (status !== 'all' && row.status !== status) return false
  if (origin !== 'all' && row.originKey !== origin) return false
  if (layer !== 'all' && row.layer !== layer) return false
  // 后端能力跨端：按端筛选时只保留该端页面实际调用到的后端功能。
  if (
    channel !== 'all' &&
    row.layer === 'backend' &&
    !row.referencedByChannels.includes(channel)
  ) {
    return false
  }
  if (!keyword) return true
  const haystack = [
    row.name,
    row.code ?? '',
    ctx.moduleName,
    ctx.pageName,
    ...row.backendDependencies,
  ]
    .join(' ')
    .toLowerCase()
  return haystack.includes(keyword)
}

/**
 * 按搜索词与筛选项裁剪树，并按保留下来的行重算各级工时与数量。
 *
 * 关键词同时匹配功能名、编号、所属模块、所属页面与后端依赖名：搜页面名能捞出该页
 * 全部功能，搜后端能力名能捞出依赖它的页面功能。
 */
export function filterScopeTree(
  nodes: readonly ScopeNode[],
  filters: ScopeTreeFilters,
): ScopeNode[] {
  const keyword = (filters.keyword ?? '').trim().toLowerCase()
  const channelFilter = filters.channel ?? 'all'
  const active = hasActiveScopeFilters(filters)

  const sumHours = (list: readonly ScopeNode[]) =>
    list.reduce((sum, node) => sum + node.hours, 0)
  const sumFeatures = (list: readonly ScopeNode[]) =>
    list.reduce((sum, node) => sum + node.featureCount, 0)
  // 页面数按子节点累加：端下面是模块、模块下面才是页面，
  // 只数直接子节点会让端级页面数恒为 0。
  const sumPages = (list: readonly ScopeNode[]) =>
    list.reduce((sum, node) => sum + node.pageCount, 0)

  const walk = (
    list: readonly ScopeNode[],
    ctx: { moduleName: string; pageName: string },
  ): ScopeNode[] => {
    const result: ScopeNode[] = []
    for (const node of list) {
      if (node.kind === 'feature') {
        if (!node.feature) continue
        if (!matchesRow(node.feature, ctx, filters, keyword)) continue
        result.push(node)
        continue
      }
      if (node.kind === 'channel') {
        if (channelFilter !== 'all' && node.channel !== channelFilter) continue
        const children = walk(node.children ?? [], ctx)
        if (children.length === 0) continue
        result.push({
          ...node,
          hours: sumHours(children),
          featureCount: sumFeatures(children),
          pageCount: sumPages(children),
          children,
        })
        continue
      }
      if (node.kind === 'module') {
        const children = walk(node.children ?? [], {
          moduleName: node.name,
          pageName: '',
        })
        if (children.length === 0) continue
        result.push({
          ...node,
          hours: sumHours(children),
          featureCount: sumFeatures(children),
          pageCount: sumPages(children),
          children,
        })
        continue
      }
      if (node.kind === 'page') {
        const children = walk(node.children ?? [], {
          moduleName: node.moduleName ?? '',
          pageName: node.name,
        })
        // 有筛选时只保留还挂着功能的页面；空自定义页在筛选态下隐藏。
        if (active && children.length === 0) continue
        result.push({
          ...node,
          hours: sumHours(children),
          featureCount: children.length,
          children,
        })
        continue
      }
      // 顶层 backend 节点（children 是 module 节点）
      const children = walk(node.children ?? [], {
        moduleName: node.moduleName ?? '',
        pageName: node.name,
      })
      if (children.length === 0) continue
      result.push({
        ...node,
        hours: sumHours(children),
        featureCount: sumFeatures(children),
        children,
      })
    }
    return result
  }

  return walk(nodes, { moduleName: '', pageName: '' })
}
