import type { ProjectRequirement } from '../../api/client.ts'
import { channelEndpointName } from './pageListModel.ts'
import {
  buildExcelScopeRows,
  type ExcelScopeRow,
  formatModulePath,
  rawModulePathOfFeature,
  type ScopeChannelKey,
} from './scopeExcelModel.ts'
import type {
  ScopeFeatureRow,
  ScopeNode,
  ScopePageInfo,
} from './scopeTreeModel.ts'

export type MindmapMode = 'page' | 'module'

export type MindmapNodeKind =
  | 'root'
  | 'channel'
  | 'page'
  | 'block'
  | 'backendModule'
  | 'module'
  | 'backend'
  | 'feature'

export type DraftPlacement = {
  relation: 'child' | 'sibling'
  anchorNodeId: string
}

export type MindmapNodeMeta = {
  id: string
  kind: MindmapNodeKind
  label: string
  level: number
  channel?: ScopeChannelKey
  moduleName?: string
  pageName?: string
  blockName?: string
  rawModulePath?: string
  pageInfo?: ScopePageInfo
  feature?: ScopeFeatureRow
  affectedRequirements: ProjectRequirement[]
  canRename: boolean
}

export const MINDMAP_DRAFT_NODE_ID = '__draft__'
export const MINDMAP_DRAFT_NODE_LABEL = '新节点'

function escapeMd(text: string): string {
  const cleaned = text
    .replace(/[\r\n]+/g, ' ')
    .replace(/[#*`]/g, '')
    .trim()
  return cleaned || '未命名节点'
}

export function channelToCreateTarget(channel?: ScopeChannelKey): {
  terminal?: string
  layer?: 'frontend' | 'backend'
} {
  if (channel === 'mobile') return { terminal: 'miniapp' }
  if (channel === 'screen') return { terminal: 'screen' }
  if (channel === 'backend') return { layer: 'backend' }
  return { terminal: 'web' }
}

function collectRequirementsFromRows(
  rows: readonly ExcelScopeRow[],
): ProjectRequirement[] {
  const list: ProjectRequirement[] = []
  for (const row of rows) {
    if (row.feature?.requirement) list.push(row.feature.requirement)
  }
  return list
}

function renderFeatureLabel(row: ScopeFeatureRow): string {
  const suffix = row.status === 'draft' ? '（待采纳）' : ''
  return `${escapeMd(row.name)}${suffix}`
}

/**
 * 将统一方案清单树投影为与明细表同源的思维导图：
 * - `page`（默认 · 按页面组织）：项目 → 端 → 一级(页面 / 后端) → 二级(功能块，若全页无拆块则直挂功能) → 三级(功能点)
 * - `module`（按业务模块）：项目 → 一级(模块) → 二级(页面 / 后端能力) → 三级(功能点)
 */
export function buildUnifiedMindmapMarkdown(input: {
  projectName: string
  nodes: readonly ScopeNode[]
  totalFeaturesCount: number
  mode: MindmapMode
  draftPlacement?: DraftPlacement | null
}): {
  markdown: string
  lineMetaMap: Map<number, MindmapNodeMeta>
  metaById: Map<string, MindmapNodeMeta>
} {
  const {
    projectName,
    nodes,
    totalFeaturesCount,
    mode,
    draftPlacement = null,
  } = input

  const lines: string[] = []
  const lineMetaMap = new Map<number, MindmapNodeMeta>()
  const metaById = new Map<string, MindmapNodeMeta>()

  const pushLine = (line: string, meta: MindmapNodeMeta) => {
    const idx = lines.length
    lines.push(line)
    lineMetaMap.set(idx, meta)
    metaById.set(meta.id, meta)
  }

  let draftEmitted = false
  const emitDraft = (
    prefix: string,
    level: number,
    ctx: {
      channel?: ScopeChannelKey
      moduleName?: string
      pageName?: string
      blockName?: string
    },
  ) => {
    if (draftEmitted) return
    draftEmitted = true
    pushLine(`${prefix} ${MINDMAP_DRAFT_NODE_LABEL}`, {
      id: MINDMAP_DRAFT_NODE_ID,
      kind: 'feature',
      label: MINDMAP_DRAFT_NODE_LABEL,
      level,
      channel: ctx.channel,
      moduleName: ctx.moduleName,
      pageName: ctx.pageName,
      blockName: ctx.blockName,
      affectedRequirements: [],
      canRename: false,
    })
  }

  const maybeDraft = (
    relation: 'child' | 'sibling',
    anchorId: string,
    prefix: string,
    level: number,
    ctx: {
      channel?: ScopeChannelKey
      moduleName?: string
      pageName?: string
      blockName?: string
    },
  ) => {
    if (
      draftPlacement &&
      !draftEmitted &&
      draftPlacement.relation === relation &&
      draftPlacement.anchorNodeId === anchorId
    ) {
      emitDraft(prefix, level, ctx)
    }
  }

  pushLine(`# ${escapeMd(projectName)}（本期 ${totalFeaturesCount} 项）`, {
    id: 'root',
    kind: 'root',
    label: projectName,
    level: 0,
    affectedRequirements: [],
    canRename: false,
  })

  if (mode === 'page') {
    const excelRows = buildExcelScopeRows(nodes)
    const channelOrder: ScopeChannelKey[] = []
    const rowsByChannel = new Map<ScopeChannelKey, ExcelScopeRow[]>()

    for (const row of excelRows) {
      let bucket = rowsByChannel.get(row.channel)
      if (!bucket) {
        bucket = []
        rowsByChannel.set(row.channel, bucket)
        channelOrder.push(row.channel)
      }
      bucket.push(row)
    }

    for (const channel of channelOrder) {
      const chRows = rowsByChannel.get(channel) ?? []
      const chLabel = chRows[0]?.channelLabel ?? 'PC 管理后台'
      const chFeatureRows = chRows.filter((r) => !r.isEmptyPage && r.feature)
      const chId = `ch:${channel}`

      pushLine(`## ${escapeMd(chLabel)}（${chFeatureRows.length} 项）`, {
        id: chId,
        kind: 'channel',
        label: chLabel,
        level: 1,
        channel,
        affectedRequirements: collectRequirementsFromRows(chRows),
        canRename: false,
      })

      // 同一端下按一级页面 / 后端模块分组
      const l1Order: string[] = []
      const rowsByL1 = new Map<string, ExcelScopeRow[]>()
      for (const row of chRows) {
        let bucket = rowsByL1.get(row.l1)
        if (!bucket) {
          bucket = []
          rowsByL1.set(row.l1, bucket)
          l1Order.push(row.l1)
        }
        bucket.push(row)
      }

      for (const l1Name of l1Order) {
        const l1Rows = rowsByL1.get(l1Name) ?? []
        const firstRow = l1Rows[0]
        const isBackendGroup =
          channel === 'backend' || Boolean(firstRow?.isBackend)
        const l1Features = l1Rows.filter((r) => !r.isEmptyPage && r.feature)
        const pageInfo = firstRow?.pageInfo
        const moduleName = firstRow?.moduleName || '核心业务模块'
        const l1Id = isBackendGroup
          ? `ch:${channel}::bmod:${l1Name}`
          : `ch:${channel}::page:${pageInfo?.identityKey ?? l1Name}`

        pushLine(`### ${escapeMd(l1Name)}（${l1Features.length} 项）`, {
          id: l1Id,
          kind: isBackendGroup ? 'backendModule' : 'page',
          label: l1Name,
          level: 2,
          channel,
          moduleName,
          pageName: isBackendGroup ? undefined : l1Name,
          pageInfo,
          affectedRequirements: collectRequirementsFromRows(l1Rows),
          canRename:
            isBackendGroup || l1Name !== '后端'
              ? !isBackendGroup || firstRow?.channel === 'backend'
              : false,
        })

        // 判断该一级页面下是否有明确的二级功能块
        const hasNamedBlocks = l1Features.some((r) => r.l2 !== '—')

        if (!hasNamedBlocks) {
          for (const row of l1Features) {
            const feat = row.feature
            if (!feat) continue
            const featId = `feat:${feat.rowId}`
            const rawPath = rawModulePathOfFeature(feat, row.moduleName)
            pushLine(`- **${renderFeatureLabel(feat)}**`, {
              id: featId,
              kind: 'feature',
              label: feat.name,
              level: 3,
              channel,
              moduleName: row.moduleName,
              pageName: isBackendGroup ? undefined : row.pageName,
              rawModulePath: rawPath,
              pageInfo: row.pageInfo,
              feature: feat,
              affectedRequirements: feat.requirement ? [feat.requirement] : [],
              canRename:
                feat.status === 'confirmed' && Boolean(feat.requirement),
            })
            maybeDraft('child', featId, '  -', 4, {
              channel,
              moduleName: row.moduleName,
              pageName: isBackendGroup ? undefined : row.pageName,
            })
            maybeDraft('sibling', featId, '-', 3, {
              channel,
              moduleName: row.moduleName,
              pageName: isBackendGroup ? undefined : row.pageName,
            })
          }
        } else {
          const l2Order: string[] = []
          const rowsByL2 = new Map<string, ExcelScopeRow[]>()
          for (const row of l1Features) {
            let bucket = rowsByL2.get(row.l2)
            if (!bucket) {
              bucket = []
              rowsByL2.set(row.l2, bucket)
              l2Order.push(row.l2)
            }
            bucket.push(row)
          }

          for (const l2Name of l2Order) {
            const blockRows = rowsByL2.get(l2Name) ?? []
            if (l2Name === '—') {
              for (const row of blockRows) {
                const feat = row.feature
                if (!feat) continue
                const featId = `feat:${feat.rowId}`
                const rawPath = rawModulePathOfFeature(feat, row.moduleName)
                pushLine(`- **${renderFeatureLabel(feat)}**`, {
                  id: featId,
                  kind: 'feature',
                  label: feat.name,
                  level: 3,
                  channel,
                  moduleName: row.moduleName,
                  pageName: isBackendGroup ? undefined : row.pageName,
                  rawModulePath: rawPath,
                  pageInfo: row.pageInfo,
                  feature: feat,
                  affectedRequirements: feat.requirement
                    ? [feat.requirement]
                    : [],
                  canRename:
                    feat.status === 'confirmed' && Boolean(feat.requirement),
                })
                maybeDraft('child', featId, '  -', 4, {
                  channel,
                  moduleName: row.moduleName,
                  pageName: isBackendGroup ? undefined : row.pageName,
                })
                maybeDraft('sibling', featId, '-', 3, {
                  channel,
                  moduleName: row.moduleName,
                  pageName: isBackendGroup ? undefined : row.pageName,
                })
              }
              continue
            }

            const blockId = `${l1Id}::blk:${l2Name}`
            pushLine(`- ${escapeMd(l2Name)}（${blockRows.length} 项）`, {
              id: blockId,
              kind: 'block',
              label: l2Name,
              level: 3,
              channel,
              moduleName,
              pageName: isBackendGroup ? undefined : l1Name,
              blockName: l2Name,
              pageInfo,
              affectedRequirements: collectRequirementsFromRows(blockRows),
              canRename: true,
            })

            for (const row of blockRows) {
              const feat = row.feature
              if (!feat) continue
              const featId = `feat:${feat.rowId}`
              const rawPath = rawModulePathOfFeature(feat, row.moduleName)
              pushLine(`  - **${renderFeatureLabel(feat)}**`, {
                id: featId,
                kind: 'feature',
                label: feat.name,
                level: 4,
                channel,
                moduleName: row.moduleName,
                pageName: isBackendGroup ? undefined : row.pageName,
                blockName: l2Name,
                rawModulePath: rawPath,
                pageInfo: row.pageInfo,
                feature: feat,
                affectedRequirements: feat.requirement
                  ? [feat.requirement]
                  : [],
                canRename:
                  feat.status === 'confirmed' && Boolean(feat.requirement),
              })
              maybeDraft('child', featId, '    -', 5, {
                channel,
                moduleName: row.moduleName,
                pageName: isBackendGroup ? undefined : row.pageName,
                blockName: l2Name,
              })
              maybeDraft('sibling', featId, '  -', 4, {
                channel,
                moduleName: row.moduleName,
                pageName: isBackendGroup ? undefined : row.pageName,
                blockName: l2Name,
              })
            }

            maybeDraft('child', blockId, '  -', 4, {
              channel,
              moduleName,
              pageName: isBackendGroup ? undefined : l1Name,
              blockName: l2Name,
            })
            maybeDraft('sibling', blockId, '-', 3, {
              channel,
              moduleName,
              pageName: isBackendGroup ? undefined : l1Name,
            })
          }
        }

        maybeDraft('child', l1Id, '-', 3, {
          channel,
          moduleName,
          pageName: isBackendGroup ? undefined : l1Name,
        })
        maybeDraft('sibling', l1Id, '###', 2, {
          channel,
          moduleName,
        })
      }

      maybeDraft('child', chId, '###', 2, { channel })
      maybeDraft('sibling', chId, '##', 1, { channel })
    }

    maybeDraft('child', 'root', '##', 1, { channel: 'admin' })
    maybeDraft('sibling', 'root', '##', 1, { channel: 'admin' })
    return { markdown: lines.join('\n'), lineMetaMap, metaById }
  }

  // mode === 'module'（按业务模块视角）：项目 → 一级模块 → 二级页面 / 后端能力 → 三级功能
  const moduleOrder: string[] = []
  type ModulePageGroup = {
    kind: 'page' | 'backend'
    label: string
    channel: ScopeChannelKey
    pageName: string
    pageInfo?: ScopePageInfo
    features: ScopeFeatureRow[]
  }
  const moduleBuckets = new Map<
    string,
    { pages: ModulePageGroup[]; backendFeatures: ScopeFeatureRow[] }
  >()

  const ensureModuleBucket = (moduleName: string) => {
    let bucket = moduleBuckets.get(moduleName)
    if (!bucket) {
      bucket = { pages: [], backendFeatures: [] }
      moduleBuckets.set(moduleName, bucket)
      moduleOrder.push(moduleName)
    }
    return bucket
  }

  for (const topNode of nodes) {
    const ch: ScopeChannelKey =
      topNode.kind === 'backend' ? 'backend' : (topNode.channel ?? 'admin')
    for (const modNode of topNode.children ?? []) {
      const moduleName =
        (modNode.moduleName ?? modNode.name).trim() || '核心业务模块'
      const bucket = ensureModuleBucket(moduleName)
      if (ch === 'backend') {
        for (const child of modNode.children ?? []) {
          if (child.kind === 'feature' && child.feature) {
            bucket.backendFeatures.push(child.feature)
          } else {
            for (const nested of child.children ?? []) {
              if (nested.feature) bucket.backendFeatures.push(nested.feature)
            }
          }
        }
        continue
      }
      for (const groupNode of modNode.children ?? []) {
        const features = (groupNode.children ?? [])
          .map((f) => f.feature)
          .filter((f): f is ScopeFeatureRow => Boolean(f))
        if (groupNode.kind === 'backend') {
          bucket.backendFeatures.push(...features)
          continue
        }
        const pageName =
          (groupNode.page?.name ?? groupNode.name).trim() || '未命名页面'
        bucket.pages.push({
          kind: 'page',
          label: pageName,
          channel: ch,
          pageName,
          pageInfo: groupNode.page,
          features,
        })
      }
    }
  }

  for (const moduleName of moduleOrder) {
    const bucket = moduleBuckets.get(moduleName)
    if (!bucket) continue
    const nameCounts = new Map<string, number>()
    for (const p of bucket.pages) {
      nameCounts.set(p.pageName, (nameCounts.get(p.pageName) ?? 0) + 1)
    }

    const groups: ModulePageGroup[] = [
      ...bucket.pages.map((p) => ({
        ...p,
        label:
          (nameCounts.get(p.pageName) ?? 0) > 1 && p.channel !== 'backend'
            ? `${p.pageName} · ${channelEndpointName(p.channel)}`
            : p.pageName,
      })),
      ...(bucket.backendFeatures.length > 0
        ? [
            {
              kind: 'backend' as const,
              label: '后端能力',
              channel: 'backend' as const,
              pageName: '后端能力',
              features: bucket.backendFeatures,
            },
          ]
        : []),
    ]

    const allModuleFeatures = groups.flatMap((g) => g.features)
    const modReqs = allModuleFeatures
      .map((f) => f.requirement)
      .filter((r): r is ProjectRequirement => Boolean(r))
    const modId = `mod:${moduleName}`

    pushLine(`## ${escapeMd(moduleName)}（${allModuleFeatures.length} 项）`, {
      id: modId,
      kind: 'module',
      label: moduleName,
      level: 1,
      moduleName,
      affectedRequirements: modReqs,
      canRename: true,
    })

    for (const grp of groups) {
      const grpId =
        grp.kind === 'backend'
          ? `${modId}::backend`
          : `${modId}::page:${grp.channel}::${grp.pageInfo?.identityKey ?? grp.pageName}`
      const grpReqs = grp.features
        .map((f) => f.requirement)
        .filter((r): r is ProjectRequirement => Boolean(r))

      pushLine(`- ${escapeMd(grp.label)}（${grp.features.length} 项）`, {
        id: grpId,
        kind: grp.kind,
        label: grp.pageName,
        level: 2,
        channel: grp.channel,
        moduleName,
        pageName: grp.kind === 'page' ? grp.pageName : undefined,
        pageInfo: grp.pageInfo,
        affectedRequirements: grpReqs,
        canRename: grp.kind === 'page',
      })

      for (const row of grp.features) {
        const featId = `feat:${row.rowId}`
        const rawPath = rawModulePathOfFeature(row, moduleName)
        pushLine(`  - **${renderFeatureLabel(row)}**`, {
          id: featId,
          kind: 'feature',
          label: row.name,
          level: 3,
          channel: grp.channel,
          moduleName,
          pageName: grp.kind === 'page' ? grp.pageName : undefined,
          rawModulePath: rawPath,
          pageInfo: grp.pageInfo,
          feature: row,
          affectedRequirements: row.requirement ? [row.requirement] : [],
          canRename: row.status === 'confirmed' && Boolean(row.requirement),
        })
        maybeDraft('child', featId, '    -', 4, {
          channel: grp.channel,
          moduleName,
          pageName: grp.kind === 'page' ? grp.pageName : undefined,
        })
        maybeDraft('sibling', featId, '  -', 3, {
          channel: grp.channel,
          moduleName,
          pageName: grp.kind === 'page' ? grp.pageName : undefined,
        })
      }

      maybeDraft('child', grpId, '  -', 3, {
        channel: grp.channel,
        moduleName,
        pageName: grp.kind === 'page' ? grp.pageName : undefined,
      })
      maybeDraft('sibling', grpId, '-', 2, {
        channel: grp.channel,
        moduleName,
      })
    }

    maybeDraft('child', modId, '-', 2, { moduleName })
    maybeDraft('sibling', modId, '##', 1, {})
  }

  maybeDraft('child', 'root', '##', 1, {})
  maybeDraft('sibling', 'root', '##', 1, {})
  return { markdown: lines.join('\n'), lineMetaMap, metaById }
}

/** 根据修改后的模块/页面生成同模块路径，供脑图创建或编辑功能块复用。 */
export function buildCreatedModulePath(
  moduleName?: string,
  blockName?: string,
): string | undefined {
  const mod = (moduleName ?? '').trim()
  const blk = (blockName ?? '').trim()
  if (blk && blk !== '—') {
    return formatModulePath(mod || '核心业务模块', blk)
  }
  return mod || undefined
}
