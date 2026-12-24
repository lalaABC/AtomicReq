import type { ProjectDetail, ProjectRequirement } from '../../api/client'

export type PageChannel = 'mobile' | 'admin' | 'screen'

export type ProjectPageEntry = {
  id: string
  /** 改端用的稳定键：与端无关（模块 + 页面名），自定义页面用自身 id。 */
  identityKey: string
  pageCode: string
  name: string
  channel: PageChannel
  channelLabel: string
  module: string
  description?: string
  featureNames: string[]
  requirementIds: string[]
  includeInPrototype: boolean
  isCustom: boolean
  isChannelOverridden: boolean
}

export type CustomPageDraft = {
  id: string
  name: string
  channel: PageChannel
  module: string
  description?: string
}

/** AI 产出的实现层；unknown 表示模型没给、规则也判不出来。 */
export type FeatureLayer = 'frontend' | 'backend' | 'both' | 'unknown'

export type StoredPageListState = {
  customPages: CustomPageDraft[]
  excludedPageIds: string[]
  /** 人工改端：identityKey → 端。自动判定判错时由用户纠正，优先于自动规则。 */
  channelOverrides: Record<string, PageChannel>
  /** 人工改实现层：功能 id → 层。AI 判错时纠正。 */
  layerOverrides: Record<string, Exclude<FeatureLayer, 'unknown'>>
  /** 人工改所属页面：功能 id → 页面名。 */
  pageOverrides: Record<string, string>
}

export function emptyPageListState(): StoredPageListState {
  return {
    customPages: [],
    excludedPageIds: [],
    channelOverrides: {},
    layerOverrides: {},
    pageOverrides: {},
  }
}

type PageEntryDraft = {
  id: string
  identityKey: string
  legacyId?: string
  name: string
  channel: PageChannel
  module: string
  description?: string
  featureNames: string[]
  requirementIds: string[]
  isCustom: boolean
  isChannelOverridden: boolean
}

const STORAGE_PREFIX = 'atomicreq_page_list_v1:'
const DIRECT_PROTO_FLAG_PREFIX = 'atomicreq_direct_proto_from_pages:'
const LEGACY_PAGE_ID_RE = /^page_(?:mobile|admin|screen)_\d+$/
/** 旧版稳定 ID 把端编进了键里，改端后 id 会变；这里把端前缀去掉后映射到新 ID。 */
const LEGACY_CHANNEL_SCOPED_ID_RE = /^page_(?:mobile|admin|screen)::/

const BACKEND_ONLY_RE =
  /(?:回调|对账|定时同步|数据同步|异步任务|消息队列|webhook|接口对接|渠道对接|风控引擎|分账清算|任务调度|自动催办|日志归档|数据隔离)/i

const MOBILE_RE =
  /(?:小程序|移动端|app|h5|微信|用户端|客户端|骑手|司机端|业主端)/i
const SCREEN_RE = /(?:大屏|监控屏|驾驶舱|看板大屏|实时大屏)/i

/**
 * 端缺失时的语义兜底关键词。
 * 后台管理语义优先于客户端语义：例如「操作日志查询」既含「日志」也含「查询」，
 * 它属于管理后台。
 */
const ADMIN_SEMANTIC_RE =
  /(?:后台|管理|审核|审批|权限|角色|员工|账号|日志|字典|配置|参数|导入|导出|维护|运营|统计|看板|对账|结算|排班|设置|系统)/i
const CLIENT_SEMANTIC_RE =
  /(?:展示|查询|列表|详情|首页|搜索|检索|收藏|反馈|个人|我的|指南|目录|轮播|登录|注册|预约|下单|支付|消息|通知|扫码|分享|评价|评论)/i

export function channelLabelOf(channel: PageChannel): string {
  if (channel === 'mobile') return '移动端 / 小程序'
  if (channel === 'screen') return '数据大屏'
  return 'PC 管理后台'
}

export function channelEndpointName(channel: PageChannel): string {
  if (channel === 'mobile') return '移动端'
  if (channel === 'screen') return '数据大屏'
  return 'PC后台'
}

export function inferChannel(
  terminal?: string | null,
  name?: string | null,
  modulePath?: string | null,
): PageChannel {
  const combined = `${terminal || ''} ${name || ''} ${modulePath || ''}`
  if (SCREEN_RE.test(combined)) return 'screen'
  if (MOBILE_RE.test(combined)) return 'mobile'
  return 'admin'
}

/**
 * 需求的页面归属端。
 *
 * 1. 需求显式填了使用端：一律尊重，只看端本身（大屏 → 移动端 → 后台）。
 * 2. 端为空（AI 装配路径的历史数据常见）：结合项目已声明的业务端与需求语义判断——
 *    后台管理语义归 PC 后台；客户端语义在项目确实有移动端时归移动端；判不出来保守归后台。
 */
export function resolveRequirementChannel(
  req: Pick<
    ProjectRequirement,
    'terminal' | 'name' | 'custom_module_path' | 'module_path'
  >,
  project?: Pick<ProjectDetail, 'endpoints'> | null,
): PageChannel {
  const terminal = (req.terminal || '').trim()
  if (terminal) {
    if (SCREEN_RE.test(terminal)) return 'screen'
    if (MOBILE_RE.test(terminal)) return 'mobile'
    return 'admin'
  }
  const combined = `${req.name || ''} ${modulePathOf(req)}`
  if (SCREEN_RE.test(combined)) return 'screen'
  if (ADMIN_SEMANTIC_RE.test(combined)) return 'admin'
  const endpoints = (project?.endpoints || []).join(' ')
  const projectHasMobile = MOBILE_RE.test(endpoints)
  if (CLIENT_SEMANTIC_RE.test(combined) && projectHasMobile) return 'mobile'
  return 'admin'
}

function modulePathOf(
  req: Pick<ProjectRequirement, 'custom_module_path' | 'module_path'>,
): string {
  return (req.custom_module_path || req.module_path || '').trim()
}

export function isBackendOnlyRequirement(req: ProjectRequirement): boolean {
  const text = `${req.name || ''} ${req.description || ''}`
  if (
    /(?:页面|工作台|看板|表单|列表|详情|商城|购物车|弹窗)/.test(req.name || '')
  ) {
    return false
  }
  return BACKEND_ONLY_RE.test(text)
}

function readOverrides<T extends string>(
  raw: unknown,
  allowed: readonly T[],
): Record<string, T> {
  const result: Record<string, T> = {}
  if (!raw || typeof raw !== 'object') return result
  for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
    if (
      typeof value === 'string' &&
      (allowed as readonly string[]).includes(value)
    ) {
      result[key] = value as T
    }
  }
  return result
}

function readPageOverrides(raw: unknown): Record<string, string> {
  const result: Record<string, string> = {}
  if (!raw || typeof raw !== 'object') return result
  for (const [key, value] of Object.entries(raw as Record<string, unknown>)) {
    if (typeof value === 'string' && value.trim()) result[key] = value.trim()
  }
  return result
}

export function loadStoredPageListState(
  projectId: string,
): StoredPageListState {
  if (typeof window === 'undefined') return emptyPageListState()
  try {
    const raw = window.localStorage.getItem(`${STORAGE_PREFIX}${projectId}`)
    if (!raw) return emptyPageListState()
    const parsed = JSON.parse(raw) as Partial<StoredPageListState>
    return {
      customPages: Array.isArray(parsed.customPages) ? parsed.customPages : [],
      excludedPageIds: Array.isArray(parsed.excludedPageIds)
        ? parsed.excludedPageIds
        : [],
      channelOverrides: readOverrides(parsed.channelOverrides, [
        'mobile',
        'admin',
        'screen',
      ] as const),
      layerOverrides: readOverrides(parsed.layerOverrides, [
        'frontend',
        'backend',
        'both',
      ] as const),
      pageOverrides: readPageOverrides(parsed.pageOverrides),
    }
  } catch {
    return emptyPageListState()
  }
}

export function saveStoredPageListState(
  projectId: string,
  state: StoredPageListState,
): void {
  if (typeof window === 'undefined') return
  try {
    window.localStorage.setItem(
      `${STORAGE_PREFIX}${projectId}`,
      JSON.stringify(state),
    )
  } catch {
    // ignore storage quota errors
  }
}

export function markDirectProtoFromPages(projectId: string): void {
  if (typeof window === 'undefined') return
  try {
    window.sessionStorage.setItem(
      `${DIRECT_PROTO_FLAG_PREFIX}${projectId}`,
      String(Date.now()),
    )
  } catch {
    // ignore
  }
}

export function consumeDirectProtoFromPages(projectId: string): boolean {
  if (typeof window === 'undefined') return false
  try {
    const key = `${DIRECT_PROTO_FLAG_PREFIX}${projectId}`
    const val = window.sessionStorage.getItem(key)
    if (!val) return false
    window.sessionStorage.removeItem(key)
    return true
  } catch {
    return false
  }
}

function pagePartsFromRequirement(
  req: ProjectRequirement,
  projectName = '',
): {
  moduleName: string
  pageName: string
} {
  const rawPath = modulePathOf(req)
  const parts = rawPath
    .split(/[/>]/)
    .map((s) => s.trim())
    .filter(Boolean)
  const moduleName = parts[0] || '核心业务模块'
  // AI 给的页面名优先；但若把整套项目的通用独立功能都懒写成「项目名」且无二级路径，
  // 回退到功能名，避免不同模块的页面全部同名撞车。
  const explicit = (req.page_name || '').trim()
  const normProject = projectName.trim().toLowerCase()
  const reqName = (req.name || '').trim()
  const isLazyProjectTitle =
    Boolean(explicit) &&
    Boolean(normProject) &&
    explicit.toLowerCase() === normProject &&
    parts.length < 2 &&
    Boolean(reqName) &&
    reqName.toLowerCase() !== normProject
  const pageName =
    (isLazyProjectTitle ? reqName : explicit) ||
    (parts.length >= 2 ? parts[1] : reqName || '未命名页面')
  return { moduleName, pageName }
}

/**
 * 功能的实现层：人工纠偏 > AI 产出 > 规则兜底。
 * 规则兜底沿用纯后台能力判定，判不出来记 unknown，由清单按前端功能展示。
 */
export function resolveFeatureLayer(
  source: {
    layer?: string | null
    name?: string | null
    description?: string | null
  },
  override?: Exclude<FeatureLayer, 'unknown'> | null,
): { layer: FeatureLayer; source: 'manual' | 'ai' | 'rule' } {
  if (override) return { layer: override, source: 'manual' }
  const raw = (source.layer || '').trim().toLowerCase()
  if (raw === 'frontend' || raw === 'backend' || raw === 'both') {
    return { layer: raw, source: 'ai' }
  }
  if (isBackendOnlyRequirement(source as ProjectRequirement)) {
    return { layer: 'backend', source: 'rule' }
  }
  return { layer: 'unknown', source: 'rule' }
}

/** 与端无关的页面身份键：改端不会改变它，跳过/纳入的选择也不会丢。 */
export function pageIdentityKey(moduleName: string, pageName: string): string {
  return JSON.stringify([moduleName.toLowerCase(), pageName.toLowerCase()])
}

export function deriveProjectPages(
  project: ProjectDetail,
  stored?: StoredPageListState,
): {
  uiPages: ProjectPageEntry[]
  backendOnlyRequirements: ProjectRequirement[]
} {
  const state = stored ?? loadStoredPageListState(project.id)
  const { entries, backendOnlyRequirements } = buildPageEntries(
    project,
    state.customPages,
    state.channelOverrides ?? {},
    state.layerOverrides ?? {},
    state.pageOverrides ?? {},
  )
  const excludedSet = new Set(
    resolveExcludedPageIds(entries, state.excludedPageIds),
  )

  const counters: Record<PageChannel, number> = {
    mobile: 0,
    admin: 0,
    screen: 0,
  }
  const uiPages: ProjectPageEntry[] = entries.map((item) => {
    counters[item.channel] += 1
    const prefix =
      item.channel === 'mobile' ? 'M' : item.channel === 'screen' ? 'C' : 'A'
    const pageCode = `${prefix}${String(counters[item.channel]).padStart(2, '0')}`
    return {
      id: item.id,
      identityKey: item.identityKey,
      pageCode,
      name: item.name,
      channel: item.channel,
      channelLabel: channelLabelOf(item.channel),
      module: item.module,
      description: item.description,
      featureNames: item.featureNames,
      requirementIds: item.requirementIds,
      includeInPrototype: !excludedSet.has(item.id),
      isCustom: item.isCustom,
      isChannelOverridden: item.isChannelOverridden,
    }
  })

  return { uiPages, backendOnlyRequirements }
}

// 需求页的 ID 由模块 + 页面名派生，不再依赖端或插入位置，
// 这样人工改端不会让已有的「跳过/纳入」选择失效。
// 更早的版本用「端 + 序号」形式的 ID 持久化 excludedPageIds，因此同一次投影里保留
// legacyId，用于把旧选择按当前旧布局解析到稳定页面。
function generatedPageId(identityKey: string): string {
  return `page::${identityKey}`
}

function isLegacyPositionalPageId(pageId: string): boolean {
  return LEGACY_PAGE_ID_RE.test(pageId)
}

function isLegacyChannelScopedPageId(pageId: string): boolean {
  return LEGACY_CHANNEL_SCOPED_ID_RE.test(pageId)
}

function buildPageEntries(
  project: ProjectDetail,
  customPages: readonly CustomPageDraft[],
  channelOverrides: Readonly<Record<string, PageChannel>> = {},
  layerOverrides: Readonly<
    Record<string, Exclude<FeatureLayer, 'unknown'>>
  > = {},
  pageOverrides: Readonly<Record<string, string>> = {},
): {
  entries: PageEntryDraft[]
  backendOnlyRequirements: ProjectRequirement[]
} {
  // 兼容旧存储与旧调用方：没有人工改端记录时按空表处理。
  const overrides = channelOverrides ?? {}
  const included = project.requirements.filter(
    (row) => row.status === 'included',
  )

  const backendOnlyRequirements: ProjectRequirement[] = []
  const pageMap = new Map<string, PageEntryDraft>()

  // 先挂载用户手动新建的页面，确保空页面也保留且优先承接同名路径下的功能
  for (const custom of customPages) {
    const overridden = overrides[custom.id]
    const channel = overridden ?? custom.channel
    const key = `${channel}::${custom.module}::${custom.name}`.toLowerCase()
    pageMap.set(key, {
      id: custom.id,
      identityKey: custom.id,
      name: custom.name,
      channel,
      module: custom.module || '核心业务模块',
      description: custom.description,
      featureNames: [],
      requirementIds: [],
      isCustom: true,
      isChannelOverridden: Boolean(overridden),
    })
  }

  for (const req of included) {
    const layerInfo = resolveFeatureLayer(req, layerOverrides[req.id])
    if (layerInfo.layer === 'backend' || isBackendOnlyRequirement(req)) {
      backendOnlyRequirements.push(req)
      continue
    }
    const parts = pagePartsFromRequirement(req, project.name)
    const moduleName = parts.moduleName
    const pageName = pageOverrides[req.id] ?? parts.pageName
    const identityKey = pageIdentityKey(moduleName, pageName)
    const overridden = overrides[identityKey]
    const channel = overridden ?? resolveRequirementChannel(req, project)
    const key = `${channel}::${moduleName}::${pageName}`.toLowerCase()
    let entry = pageMap.get(key)
    if (!entry) {
      // 尝试按同模块同名跨端匹配用户新建页面
      const fallbackEntry = [...pageMap.values()].find(
        (p) =>
          p.name.toLowerCase() === pageName.toLowerCase() &&
          p.module.toLowerCase() === moduleName.toLowerCase(),
      )
      if (fallbackEntry) {
        entry = fallbackEntry
      } else {
        entry = {
          id: generatedPageId(identityKey),
          identityKey,
          legacyId: `page_${channel}_${pageMap.size + 1}`,
          name: pageName,
          channel,
          module: moduleName,
          featureNames: [],
          requirementIds: [],
          isCustom: false,
          isChannelOverridden: Boolean(overridden),
        }
        pageMap.set(key, entry)
      }
    }
    if (!entry.featureNames.includes(req.name)) {
      entry.featureNames.push(req.name)
    }
    entry.requirementIds.push(req.id)
  }

  const entries = [...pageMap.values()]
  // 同端不同模块出现重名页面（常见于多条需求 page_name 均写了项目名或通用词）时自动消歧
  const nameCounts = new Map<string, number>()
  for (const item of entries) {
    const k = `${item.channel}::${item.name.trim().toLowerCase()}`
    nameCounts.set(k, (nameCounts.get(k) ?? 0) + 1)
  }
  for (const item of entries) {
    if (item.isCustom) continue
    const k = `${item.channel}::${item.name.trim().toLowerCase()}`
    if ((nameCounts.get(k) ?? 0) <= 1) continue
    if (
      item.featureNames.length === 1 &&
      item.featureNames[0].trim().toLowerCase() !==
        item.name.trim().toLowerCase()
    ) {
      item.name = item.featureNames[0].trim()
    } else if (
      item.module &&
      item.module !== '核心业务模块' &&
      item.module.toLowerCase() !== item.name.trim().toLowerCase()
    ) {
      item.name = `${item.module} · ${item.name}`
    }
  }

  return { entries, backendOnlyRequirements }
}

function resolveExcludedPageIds(
  entries: readonly PageEntryDraft[],
  excludedPageIds: readonly string[],
): string[] {
  const knownIds = new Set(entries.map((entry) => entry.id))
  const legacyIdMap = new Map<string, string>()
  for (const entry of entries) {
    if (entry.legacyId) legacyIdMap.set(entry.legacyId, entry.id)
  }

  const resolved: string[] = []
  const seen = new Set<string>()
  for (const rawId of excludedPageIds) {
    // 稳定 ID（含暂时不在当前项目里的页面）原样保留；
    // 旧 positional ID 按当前旧布局解析，解析不到则丢弃，避免以后改布局时串页；
    // 旧端前缀 ID 去掉端前缀后映射到新 ID，映射不到时原样保留。
    let pageId: string | undefined = rawId
    if (!knownIds.has(rawId)) {
      if (isLegacyPositionalPageId(rawId)) {
        pageId = legacyIdMap.get(rawId)
      } else if (isLegacyChannelScopedPageId(rawId)) {
        const migrated = `page::${rawId.slice(rawId.indexOf('::') + 2)}`
        pageId = knownIds.has(migrated) ? migrated : rawId
      }
    }
    if (!pageId || seen.has(pageId)) continue
    seen.add(pageId)
    resolved.push(pageId)
  }
  return resolved
}

/**
 * 把旧浏览器保存的页面状态按当前项目与手工页布局转换一次。
 * 普通浏览只调用 deriveProjectPages，不写存储；新增、删除、改端、切换绘制前再调用本函数，
 * 让随后写回的 excludedPageIds 只包含稳定页面 ID。
 */
export function normalizeStoredPageListState(
  project: ProjectDetail,
  state: StoredPageListState,
): StoredPageListState {
  const needsMigration = state.excludedPageIds.some(
    (id) => isLegacyPositionalPageId(id) || isLegacyChannelScopedPageId(id),
  )
  if (!needsMigration) return state
  const overrides = state.channelOverrides ?? {}
  const { entries } = buildPageEntries(
    project,
    state.customPages,
    overrides,
    state.layerOverrides ?? {},
    state.pageOverrides ?? {},
  )
  return {
    customPages: state.customPages,
    excludedPageIds: resolveExcludedPageIds(entries, state.excludedPageIds),
    channelOverrides: overrides,
    layerOverrides: state.layerOverrides ?? {},
    pageOverrides: state.pageOverrides ?? {},
  }
}

/**
 * 删除自定义页面：连带清掉它自己的改端与跳过记录，其他人工纠偏一律保留。
 *
 * 曾经漏掉 layerOverrides / pageOverrides，删除一个空页面会把所有人工改层与改页面一起清零。
 */
export function removeCustomPageState(
  state: StoredPageListState,
  pageId: string,
): StoredPageListState {
  const { [pageId]: _removed, ...restOverrides } = state.channelOverrides
  return {
    ...state,
    customPages: state.customPages.filter((item) => item.id !== pageId),
    excludedPageIds: state.excludedPageIds.filter((id) => id !== pageId),
    channelOverrides: restOverrides,
  }
}

/** 人工纠偏实现层：功能 id（需求 id 或候选 id）→ 层。 */
export function setFeatureLayerState(
  state: StoredPageListState,
  featureId: string,
  layer: Exclude<FeatureLayer, 'unknown'>,
): StoredPageListState {
  return {
    ...state,
    layerOverrides: { ...state.layerOverrides, [featureId]: layer },
  }
}

/** 人工纠偏所属页面：功能 id → 页面名；空串表示撤销纠偏。 */
export function setFeaturePageState(
  state: StoredPageListState,
  featureId: string,
  pageName: string,
): StoredPageListState {
  const next = { ...state.pageOverrides }
  const trimmed = pageName.trim()
  if (trimmed) next[featureId] = trimmed
  else delete next[featureId]
  return { ...state, pageOverrides: next }
}

export function buildGeneratePayloadFromPages(
  project: ProjectDetail,
  pages: ProjectPageEntry[],
  extraInstruction?: string,
): {
  prompt: string
  pageIds: string[]
  endpoints: string[]
} {
  const selected = pages.filter((p) => p.includeInPrototype)
  const pageIds = selected.map((p) => p.pageCode)
  const endpointSet = new Set<PageChannel>()
  for (const p of selected) {
    endpointSet.add(p.channel)
  }
  const endpoints = [...endpointSet]
  const lines = [
    `请严格按照已确认的「页面清单」为项目「${project.name}」直接生成可交互产品原型（共 ${selected.length} 个页面，无需重新规划页面结构；请先抽离跨页共用组件与共享演示数据，且各页职责边界清晰、不在单页重复堆叠其他页面的功能）：`,
    ...selected.map((p) => {
      const features =
        p.featureNames.length > 0
          ? `｜包含功能：${p.featureNames.join('、')}`
          : ''
      const desc = p.description ? `｜说明：${p.description}` : ''
      return `- [${p.pageCode}] ${p.name}（${p.channelLabel} · 模块：${p.module}）${features}${desc}`
    }),
  ]
  const extra = extraInstruction?.trim()
  if (extra) {
    lines.push('', '本次生成附加要求：', extra)
  }
  return {
    prompt: lines.join('\n'),
    pageIds,
    endpoints,
  }
}
