import { Markmap } from 'markmap-view'
import type { RefObject } from 'react'
import { useEffect, useRef, useState } from 'react'
import type { ProjectDetail } from '../../api/client'
import {
  buildMarkmapPathIndex,
  buildMarkmapThemeStyle,
  type EditingState,
  mindmapBranchColor,
  type PathNodeEntry,
  transformer,
} from './scopeMindmapCanvasShared'
import type { MindmapMode, MindmapNodeMeta } from './scopeMindmapModel'
import { MINDMAP_DRAFT_NODE_ID } from './scopeMindmapModel'

type UseMarkmapStageParams = {
  project: ProjectDetail
  markdown: string
  lineMetaMap: Map<number, MindmapNodeMeta>
  hasSearchMiss: boolean
  expandLevel: number
  compact: boolean
  isFullscreen: boolean
  mode: MindmapMode
  keyword: string
  selectedNodeId: string
  selectedNodeIdRef: RefObject<string>
  editingRef: RefObject<EditingState | null>
  syncEditorRect: (
    editKey: number,
    nodeId: string,
    isLiveSync?: boolean,
  ) => boolean
  svgWrapperRef: RefObject<HTMLElement | null>
  svgRef: RefObject<SVGSVGElement | null>
  mmRef: RefObject<Markmap | null>
  pathMapRef: RefObject<Map<string, PathNodeEntry>>
  idToPathMapRef: RefObject<Map<string, string>>
}

export function useMarkmapStage({
  project,
  markdown,
  lineMetaMap,
  hasSearchMiss,
  expandLevel,
  compact,
  isFullscreen,
  mode,
  keyword,
  selectedNodeId,
  selectedNodeIdRef,
  editingRef,
  syncEditorRect,
  svgWrapperRef,
  svgRef,
  mmRef,
  pathMapRef,
  idToPathMapRef,
}: UseMarkmapStageParams) {
  const [isStageVisible, setIsStageVisible] = useState(false)
  const prevViewportKeyRef = useRef<string>('')

  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，selectedNodeIdRef 是外部传入的稳定 ref
  useEffect(() => {
    selectedNodeIdRef.current = selectedNodeId
  }, [selectedNodeId])

  // 避免父级响应式抽屉未打开（SVG 宽高为 0）时初始化 Markmap 导致 NaN/-Infinity 报错。
  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，svgWrapperRef 是外部传入的稳定 ref
  useEffect(() => {
    const wrapperEl = svgWrapperRef.current
    if (!wrapperEl) return
    const check = () => {
      const rect = wrapperEl.getBoundingClientRect()
      setIsStageVisible(rect.width > 0 && rect.height > 0)
    }
    check()
    const observer = new ResizeObserver(check)
    observer.observe(wrapperEl)
    return () => observer.disconnect()
  }, [])

  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，mm/pathMap/idToPath/editing/selectedNode 均为外部传入的稳定 ref
  useEffect(() => {
    const svgEl = svgRef.current
    if (!isStageVisible || hasSearchMiss || !svgEl) {
      mmRef.current?.destroy()
      mmRef.current = null
      pathMapRef.current = new Map()
      idToPathMapRef.current = new Map()
      return
    }

    if (mmRef.current && mmRef.current.svg.node() !== svgEl) {
      mmRef.current.destroy()
      mmRef.current = null
    }

    let cancelled = false
    const { root } = transformer.transform(markdown)
    const currentEditing = editingRef.current
    const isCreateDraftRender = currentEditing?.mode === 'create'
    const isNewInstance = !mmRef.current
    const viewportKey = `${project.id}|${mode}|${keyword}|${expandLevel}|${compact}|${isFullscreen}`
    const shouldAutoFit =
      isNewInstance || prevViewportKeyRef.current !== viewportKey
    prevViewportKeyRef.current = viewportKey

    const duration = isCreateDraftRender ? 0 : 220
    const maxNodeWidth = compact && !isFullscreen ? 220 : 280
    const horizontalSpacing = compact && !isFullscreen ? 60 : 72

    if (!mmRef.current) {
      mmRef.current = new Markmap(svgEl, {
        duration,
        maxWidth: maxNodeWidth,
        paddingX: 16,
        spacingVertical: 8,
        spacingHorizontal: horizontalSpacing,
        initialExpandLevel: expandLevel,
        color: mindmapBranchColor,
        style: buildMarkmapThemeStyle,
      })
    } else {
      mmRef.current.setOptions({
        duration,
        initialExpandLevel: expandLevel,
        maxWidth: maxNodeWidth,
        spacingHorizontal: horizontalSpacing,
        color: mindmapBranchColor,
        style: buildMarkmapThemeStyle,
      })
    }

    const mm = mmRef.current
    void mm.setData(root).then(async () => {
      if (cancelled || mmRef.current !== mm || !mm.state.data) return

      const { pathMap, idToPathMap } = buildMarkmapPathIndex(
        mm.state.data,
        lineMetaMap,
      )
      pathMapRef.current = pathMap
      idToPathMapRef.current = idToPathMap

      if (shouldAutoFit) {
        await mm.fit()
        if (cancelled || mmRef.current !== mm) return
      }

      if (isCreateDraftRender && idToPathMap.has(MINDMAP_DRAFT_NODE_ID)) {
        const draftPath = idToPathMap.get(MINDMAP_DRAFT_NODE_ID)
        const draftEntry = draftPath ? pathMap.get(draftPath) : undefined
        await mm.setHighlight(draftEntry?.markmapNode ?? null)
        if (cancelled || mmRef.current !== mm) return
        if (draftEntry?.markmapNode) {
          await mm.ensureVisible(draftEntry.markmapNode, {
            left: 48,
            right: 240,
            top: 48,
            bottom: 48,
          })
          if (cancelled || mmRef.current !== mm) return
        }
        syncEditorRect(currentEditing.editKey, MINDMAP_DRAFT_NODE_ID, false)
        return
      }

      const targetId = idToPathMap.has(selectedNodeIdRef.current)
        ? selectedNodeIdRef.current
        : 'root'
      const targetPath = idToPathMap.get(targetId)
      const targetEntry = targetPath ? pathMap.get(targetPath) : undefined
      await mm.setHighlight(targetEntry?.markmapNode ?? null)
      if (!shouldAutoFit && targetEntry?.markmapNode) {
        await mm.ensureVisible(targetEntry.markmapNode, {
          left: 40,
          right: 40,
          top: 40,
          bottom: 40,
        })
      }
    })

    return () => {
      cancelled = true
    }
  }, [
    markdown,
    lineMetaMap,
    isStageVisible,
    hasSearchMiss,
    expandLevel,
    compact,
    isFullscreen,
    mode,
    keyword,
    project.id,
    syncEditorRect,
  ])

  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，mmRef 是外部传入的稳定 ref，仅卸载清理时读取
  useEffect(() => {
    return () => {
      mmRef.current?.destroy()
      mmRef.current = null
    }
  }, [])

  return { isStageVisible }
}
