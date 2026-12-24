import type { Markmap } from 'markmap-view'
import type { RefObject } from 'react'
import { useEffect } from 'react'
import type {
  EditingState,
  EditorRect,
  PathNodeEntry,
} from './scopeMindmapCanvasShared'
import { MINDMAP_DRAFT_NODE_ID } from './scopeMindmapModel'

type UseMindmapEditorSyncParams = {
  editing: EditingState | null
  editorRect: EditorRect | null
  syncEditorRect: (
    editKey: number,
    nodeId: string,
    isLiveSync?: boolean,
  ) => boolean
  svgWrapperRef: RefObject<HTMLElement | null>
  mmRef: RefObject<Markmap | null>
  pathMapRef: RefObject<Map<string, PathNodeEntry>>
  idToPathMapRef: RefObject<Map<string, string>>
  editorInputRef: RefObject<HTMLInputElement | null>
}

/** 行内编辑器定位：重命名时先滚动到节点，再聚焦输入框并跟随画布平移缩放实时对位。 */
export function useMindmapEditorSync({
  editing,
  editorRect,
  syncEditorRect,
  svgWrapperRef,
  mmRef,
  pathMapRef,
  idToPathMapRef,
  editorInputRef,
}: UseMindmapEditorSyncParams) {
  const activeEditKey = editing?.editKey ?? null
  const syncedEditorEditKey = editorRect?.editKey ?? null
  const activeEditorTargetId =
    editing && editorRect && editorRect.editKey === editing.editKey
      ? editing.mode === 'create'
        ? MINDMAP_DRAFT_NODE_ID
        : editing.targetNodeId
      : null

  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，mm/pathMap/idToPath 均为外部传入的稳定 ref
  useEffect(() => {
    if (editing?.mode !== 'rename') return
    let cancelled = false
    const mm = mmRef.current
    const path = idToPathMapRef.current.get(editing.targetNodeId)
    const entry = path ? pathMapRef.current.get(path) : undefined

    const positionRenameEditor = async () => {
      if (mm && entry?.markmapNode) {
        mm.setOptions({ duration: 0 })
        await mm.ensureVisible(entry.markmapNode, {
          left: 48,
          right: 240,
          top: 48,
          bottom: 48,
        })
        mm.setOptions({ duration: 220 })
      }
      if (cancelled) return
      syncEditorRect(editing.editKey, editing.targetNodeId, false)
    }

    void positionRenameEditor()
    return () => {
      cancelled = true
    }
  }, [editing, syncEditorRect])

  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，editorInputRef 是外部传入的稳定 ref
  useEffect(() => {
    if (
      activeEditKey === null ||
      syncedEditorEditKey === null ||
      activeEditKey !== syncedEditorEditKey
    ) {
      return
    }
    const rafId = requestAnimationFrame(() => {
      const input = editorInputRef.current
      if (!input) return
      input.focus({ preventScroll: true })
      input.select()
    })
    return () => {
      cancelAnimationFrame(rafId)
    }
  }, [activeEditKey, syncedEditorEditKey])

  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，mm/svgWrapper 均为外部传入的稳定 ref
  useEffect(() => {
    if (activeEditKey === null || activeEditorTargetId === null) {
      return
    }
    const gEl = mmRef.current?.g.node()
    const wrapperEl = svgWrapperRef.current

    let rafId: number | null = null
    const scheduleSync = () => {
      if (rafId !== null) return
      rafId = requestAnimationFrame(() => {
        rafId = null
        syncEditorRect(activeEditKey, activeEditorTargetId, true)
      })
    }

    const mutationObserver = gEl ? new MutationObserver(scheduleSync) : null
    if (gEl && mutationObserver) {
      mutationObserver.observe(gEl, {
        attributes: true,
        attributeFilter: ['transform'],
      })
    }

    const resizeObserver = wrapperEl ? new ResizeObserver(scheduleSync) : null
    if (wrapperEl && resizeObserver) {
      resizeObserver.observe(wrapperEl)
    }

    return () => {
      if (rafId !== null) cancelAnimationFrame(rafId)
      mutationObserver?.disconnect()
      resizeObserver?.disconnect()
    }
  }, [activeEditKey, activeEditorTargetId, syncEditorRect])
}
