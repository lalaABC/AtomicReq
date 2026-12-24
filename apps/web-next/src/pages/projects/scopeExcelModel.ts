import type { FeatureLayer, PageChannel } from './pageListModel.ts'
import { channelLabelOf } from './pageListModel.ts'
import type {
  ScopeFeatureRow,
  ScopeNode,
  ScopePageInfo,
} from './scopeTreeModel.ts'

export type ScopeChannelKey = PageChannel | 'backend'

export type ExcelScopeRow = {
  key: string
  channel: ScopeChannelKey
  channelLabel: string
  /** 一级：所属页面（纯后端能力在后端端下取所属模块） */
  l1: string
  /** 二级：功能块（从模块路径拆出，无拆块显示 —） */
  l2: string
  isBackend: boolean
  /** 尚无任何功能的空自定义页面，保留占位行让表格可见且可直接加功能 */
  isEmptyPage?: boolean
  pageName: string
  moduleName: string
  pageInfo?: ScopePageInfo
  feature?: ScopeFeatureRow
  description: string
  channelSpan: number
  l1Span: number
  l2Span: number
}

const CHANNEL_RANK: Record<ScopeChannelKey, number> = {
  mobile: 0,
  admin: 1,
  screen: 2,
  backend: 3,
}

export function parseModulePathParts(
  rawPath: string | null | undefined,
): string[] {
  return (rawPath ?? '')
    .split(/[/>]/)
    .map((part) => part.trim())
    .filter(Boolean)
}

export function splitModuleHierarchy(modulePath: string | null | undefined): {
  l1: string
  l2: string
} {
  const parts = parseModulePathParts(modulePath)
  if (parts.length === 0) return { l1: '未归类模块', l2: '—' }
  if (parts.length === 1) return { l1: parts[0], l2: '—' }
  return { l1: parts[0], l2: parts.slice(1).join(' / ') }
}

export function formatModulePath(l1: string, l2: string): string {
  const cleanL1 = l1.trim() || '未归类模块'
  const cleanL2 = l2.trim()
  if (!cleanL2 || cleanL2 === '—' || cleanL2 === '-') return cleanL1
  return `${cleanL1} / ${cleanL2}`
}

/** 仅替换一级模块名，保留路径中后续层级（二级功能块等）。 */
export function replaceModuleL1Path(
  rawPath: string | null | undefined,
  nextL1: string,
): string {
  const cleanL1 = nextL1.trim() || '核心业务模块'
  const parts = parseModulePathParts(rawPath)
  const rest = parts.slice(1)
  return rest.length > 0 ? [cleanL1, ...rest].join(' / ') : cleanL1
}

/** 修改二级功能块时保留需求原有的业务模块第一段，避免把模块名误写成页面名。 */
export function replaceModuleL2Block(
  rawPath: string | null | undefined,
  fallbackL1: string,
  nextL2: string,
): string {
  const cleanL2 = nextL2.trim()
  const parts = parseModulePathParts(rawPath)
  const baseL1 = parts[0] || fallbackL1.trim() || '核心业务模块'
  if (!cleanL2 || cleanL2 === '—' || cleanL2 === '-') return baseL1
  return `${baseL1} / ${cleanL2}`
}

/** 从需求的原始模块路径（或候选配置）提取最真实的完整路径。 */
export function rawModulePathOfFeature(
  feature: ScopeFeatureRow | undefined,
  fallbackModuleName: string,
): string {
  const reqPath = (
    feature?.requirement?.custom_module_path ||
    feature?.requirement?.module_path ||
    ''
  ).trim()
  if (reqPath) return reqPath
  const cfg = (feature?.candidate?.proposed_config ?? {}) as Record<
    string,
    unknown
  >
  const candPath =
    (typeof cfg.module_path === 'string' ? cfg.module_path : '') ||
    (feature?.candidate?.module_path ?? '') ||
    (feature?.candidate?.module_l1 ?? '')
  return candPath.trim() || fallbackModuleName
}

export function resolveSecondaryBlock(
  rawModulePath: string,
  primaryPage: string,
  isBackend: boolean,
): string {
  const { l1: modL1, l2: modL2 } = splitModuleHierarchy(rawModulePath)
  if (isBackend) {
    if (modL2 !== '—') return modL2
    if (
      modL1 &&
      modL1 !== '后端' &&
      modL1 !== '后端能力' &&
      modL1 !== '核心业务模块' &&
      modL1 !== '未归类模块' &&
      modL1 !== primaryPage
    ) {
      return modL1
    }
    return '—'
  }
  if (modL2 !== '—' && modL2 !== primaryPage) return modL2
  if (
    modL1 &&
    modL1 !== primaryPage &&
    modL1 !== '核心业务模块' &&
    modL1 !== '未归类模块'
  ) {
    return modL1
  }
  return '—'
}

function featureDescriptionOf(feature: ScopeFeatureRow): string {
  const reqDesc = feature.requirement?.description?.trim()
  if (reqDesc) return reqDesc
  const candConfig = feature.candidate?.proposed_config as
    | Record<string, unknown>
    | undefined
  const candDesc =
    typeof candConfig?.description === 'string'
      ? candConfig.description.trim()
      : ''
  if (candDesc) return candDesc
  return typeof feature.candidate?.raw_text === 'string'
    ? feature.candidate.raw_text.trim()
    : ''
}

function resolveChannelMeta(topNode: ScopeNode): {
  channel: ScopeChannelKey
  channelLabel: string
  isBackendTop: boolean
} {
  if (topNode.kind === 'backend') {
    return {
      channel: 'backend',
      channelLabel: topNode.name || '后端能力',
      isBackendTop: true,
    }
  }
  const channel: PageChannel = topNode.channel ?? 'admin'
  return {
    channel,
    channelLabel: channelLabelOf(channel),
    isBackendTop: false,
  }
}

/**
 * 按「端 → 一级（页面 / 后端）→ 二级（功能块）→ 三级（功能点）」展平树节点并计算合并 rowSpan。
 * 同时保留没有任何功能的自定义空页面占位行，确保脑图或新增页在表格里即建即见。
 */
export function buildExcelScopeRows(
  nodes: readonly ScopeNode[],
): ExcelScopeRow[] {
  const raw: Array<Omit<ExcelScopeRow, 'channelSpan' | 'l1Span' | 'l2Span'>> =
    []

  const pushFeature = (input: {
    channel: ScopeChannelKey
    channelLabel: string
    l1: string
    l2: string
    isBackend: boolean
    pageName: string
    moduleName: string
    pageInfo?: ScopePageInfo
    featureNode: ScopeNode
  }) => {
    if (input.featureNode.kind !== 'feature' || !input.featureNode.feature) {
      return
    }
    const feature = input.featureNode.feature
    raw.push({
      key: feature.rowId,
      channel: input.channel,
      channelLabel: input.channelLabel,
      l1: input.l1,
      l2: input.l2,
      isBackend: input.isBackend,
      pageName: input.pageName,
      moduleName: input.moduleName,
      pageInfo: input.pageInfo,
      feature,
      description: featureDescriptionOf(feature),
    })
  }

  for (const topNode of nodes) {
    const { channel, channelLabel, isBackendTop } = resolveChannelMeta(topNode)

    for (const moduleNode of topNode.children ?? []) {
      const moduleName =
        (moduleNode.moduleName ?? moduleNode.name).trim() || '核心业务模块'

      if (isBackendTop) {
        for (const child of moduleNode.children ?? []) {
          if (child.kind === 'feature') {
            const rawPath = rawModulePathOfFeature(child.feature, moduleName)
            const l2 = resolveSecondaryBlock(rawPath, moduleName, true)
            pushFeature({
              channel,
              channelLabel,
              l1: moduleName,
              l2,
              isBackend: true,
              pageName: '后端能力',
              moduleName,
              featureNode: child,
            })
          } else {
            for (const nestedFeature of child.children ?? []) {
              const rawPath = rawModulePathOfFeature(
                nestedFeature.feature,
                moduleName,
              )
              const l2 = resolveSecondaryBlock(rawPath, moduleName, true)
              pushFeature({
                channel,
                channelLabel,
                l1: moduleName,
                l2,
                isBackend: true,
                pageName: '后端能力',
                moduleName,
                featureNode: nestedFeature,
              })
            }
          }
        }
        continue
      }

      for (const groupNode of moduleNode.children ?? []) {
        const isBackend = groupNode.kind === 'backend'
        const pageInfo = groupNode.page
        const pageName = isBackend
          ? '后端'
          : (pageInfo?.name ?? groupNode.name).trim() || '未命名页面'
        const l1 = pageName
        const featureChildren = (groupNode.children ?? []).filter(
          (f) => f.kind === 'feature' && Boolean(f.feature),
        )

        if (!isBackend && featureChildren.length === 0) {
          raw.push({
            key: `empty-page:${pageInfo?.id ?? groupNode.id}`,
            channel,
            channelLabel,
            l1,
            l2: '—',
            isBackend: false,
            isEmptyPage: true,
            pageName,
            moduleName: pageInfo?.moduleName ?? moduleName,
            pageInfo,
            description: pageInfo?.description ?? '',
          })
          continue
        }

        for (const featureNode of featureChildren) {
          const rawPath = rawModulePathOfFeature(
            featureNode.feature,
            moduleName,
          )
          const l2 = resolveSecondaryBlock(rawPath, l1, isBackend)
          pushFeature({
            channel,
            channelLabel,
            l1,
            l2,
            isBackend,
            pageName,
            moduleName: pageInfo?.moduleName ?? moduleName,
            pageInfo,
            featureNode,
          })
        }
      }
    }
  }

  // 按端序 + 同端内首次出现序稳定聚拢相同 (l1, l2)，保证跨行合并连续不拆碎
  const bucketOrder = new Map<string, number>()
  for (const item of raw) {
    const l1Key = `${item.channel}||${item.l1}`
    if (!bucketOrder.has(l1Key)) bucketOrder.set(l1Key, bucketOrder.size)
    const l2Key = `${l1Key}||${item.l2}`
    if (!bucketOrder.has(l2Key)) bucketOrder.set(l2Key, bucketOrder.size)
  }

  raw.sort((a, b) => {
    const cDiff = CHANNEL_RANK[a.channel] - CHANNEL_RANK[b.channel]
    if (cDiff !== 0) return cDiff
    if (a.isBackend !== b.isBackend) return a.isBackend ? 1 : -1
    const aL1Order = bucketOrder.get(`${a.channel}||${a.l1}`) ?? 0
    const bL1Order = bucketOrder.get(`${b.channel}||${b.l1}`) ?? 0
    if (aL1Order !== bL1Order) return aL1Order - bL1Order
    const aL2Order = bucketOrder.get(`${a.channel}||${a.l1}||${a.l2}`) ?? 0
    const bL2Order = bucketOrder.get(`${b.channel}||${b.l1}||${b.l2}`) ?? 0
    return aL2Order - bL2Order
  })

  const rows: ExcelScopeRow[] = raw.map((item) => ({
    ...item,
    channelSpan: 0,
    l1Span: 0,
    l2Span: 0,
  }))

  let i = 0
  while (i < rows.length) {
    let chEnd = i + 1
    while (chEnd < rows.length && rows[chEnd].channel === rows[i].channel) {
      chEnd += 1
    }
    rows[i].channelSpan = chEnd - i

    let j = i
    while (j < chEnd) {
      let l1End = j + 1
      while (l1End < chEnd && rows[l1End].l1 === rows[j].l1) {
        l1End += 1
      }
      rows[j].l1Span = l1End - j

      let k = j
      while (k < l1End) {
        let l2End = k + 1
        while (l2End < l1End && rows[l2End].l2 === rows[k].l2) {
          l2End += 1
        }
        rows[k].l2Span = l2End - k
        k = l2End
      }
      j = l1End
    }
    i = chEnd
  }

  return rows
}

/**
 * 行内修改总工时时，按现有五岗位比例缩放（保留 0.5h 精度）并修正最大岗位误差使总和精确对齐。
 */
export function scaleEstimateToHours(
  estimate: Record<string, number> | null | undefined,
  targetHours: number,
  layer: FeatureLayer,
): Record<string, number> {
  const cleanTarget = Math.max(0, Math.round(targetHours * 2) / 2)
  const roles = ['product', 'design', 'frontend', 'backend', 'test'] as const
  const current: Record<string, number> = {}
  let sum = 0
  for (const role of roles) {
    const val = Number(estimate?.[role] ?? 0)
    const safe = Number.isFinite(val) && val > 0 ? val : 0
    current[role] = safe
    sum += safe
  }

  if (sum <= 0) {
    if (layer === 'frontend') {
      return {
        product: 0,
        design: 0,
        frontend: cleanTarget,
        backend: 0,
        test: 0,
      }
    }
    if (layer === 'backend') {
      return {
        product: 0,
        design: 0,
        frontend: 0,
        backend: cleanTarget,
        test: 0,
      }
    }
    const front = Math.round((cleanTarget / 2) * 2) / 2
    const back = Math.round((cleanTarget - front) * 2) / 2
    return { product: 0, design: 0, frontend: front, backend: back, test: 0 }
  }

  const ratio = cleanTarget / sum
  const next: Record<string, number> = {}
  let nextSum = 0
  let maxRole: string = 'backend'
  let maxVal = -1
  for (const role of roles) {
    const scaled = Math.round(current[role] * ratio * 2) / 2
    next[role] = scaled
    nextSum += scaled
    if (current[role] > maxVal) {
      maxVal = current[role]
      maxRole = role
    }
  }
  const diff = Math.round((cleanTarget - nextSum) * 2) / 2
  if (diff !== 0) {
    next[maxRole] = Math.max(0, Math.round((next[maxRole] + diff) * 2) / 2)
  }
  return next
}
