import type { Markmap } from 'markmap-view'
import type { KeyboardEvent, MouseEvent, RefObject } from 'react'
import type { ProjectDetail } from '../../api/client'
import type { EditingState, PathNodeEntry } from './scopeMindmapCanvasShared'
import {
  MINDMAP_DRAFT_NODE_ID,
  type MindmapNodeMeta,
} from './scopeMindmapModel'

type UseMindmapCanvasHandlersParams = {
  project: ProjectDetail
  isLocked: boolean
  isMutating: boolean
  editing: EditingState | null
  selectedMeta: MindmapNodeMeta
  containerRef: RefObject<HTMLElement | null>
  svgRef: RefObject<SVGSVGElement | null>
  mmRef: RefObject<Markmap | null>
  pathMapRef: RefObject<Map<string, PathNodeEntry>>
  idToPathMapRef: RefObject<Map<string, string>>
  selectedNodeIdRef: RefObject<string>
  isSubmittingRef: RefObject<boolean>
  onSelectedNodeIdChange: (id: string) => void
  startAddChild: (target: MindmapNodeMeta) => void
  startAddSibling: (target: MindmapNodeMeta) => void
  startRename: (target: MindmapNodeMeta) => void
  cancelEdit: (shouldRefocus?: boolean) => void
}

/** 画布交互：点击/双击选中节点、键盘快捷键（Tab/Enter/F2/Esc）与 SVG 导出。 */
export function useMindmapCanvasHandlers({
  project,
  isLocked,
  isMutating,
  editing,
  selectedMeta,
  containerRef,
  svgRef,
  mmRef,
  pathMapRef,
  idToPathMapRef,
  selectedNodeIdRef,
  isSubmittingRef,
  onSelectedNodeIdChange,
  startAddChild,
  startAddSibling,
  startRename,
  cancelEdit,
}: UseMindmapCanvasHandlersParams) {
  const selectMetaNode = (meta: MindmapNodeMeta) => {
    onSelectedNodeIdChange(meta.id)
    selectedNodeIdRef.current = meta.id
    const path = idToPathMapRef.current.get(meta.id)
    const entry = path ? pathMapRef.current.get(path) : undefined
    void mmRef.current?.setHighlight(entry?.markmapNode ?? null)
  }

  const handleSvgClick = (e: MouseEvent<SVGSVGElement>) => {
    if (isSubmittingRef.current) return
    const target = e.target as Element | null
    if (!target || target.closest('circle')) return
    const nodeEl = target.closest('g.markmap-node')
    const path = nodeEl?.getAttribute('data-path')
    const entry = path ? pathMapRef.current.get(path) : undefined
    if (entry && entry.meta.id !== MINDMAP_DRAFT_NODE_ID) {
      selectMetaNode(entry.meta)
    }
    containerRef.current?.focus({ preventScroll: true })
  }

  const handleSvgDoubleClickCapture = (e: MouseEvent<SVGSVGElement>) => {
    const target = e.target as Element | null
    if (!target || target.closest('circle')) return
    const nodeEl = target.closest('g.markmap-node')
    const path = nodeEl?.getAttribute('data-path')
    const entry = path ? pathMapRef.current.get(path) : undefined
    if (!entry || entry.meta.id === MINDMAP_DRAFT_NODE_ID) return

    e.preventDefault()
    e.stopPropagation()
    window.getSelection()?.removeAllRanges()
    selectMetaNode(entry.meta)
    if (!isLocked && !isMutating && entry.meta.canRename) {
      startRename(entry.meta)
    }
  }

  const handleCanvasKeyDown = (e: KeyboardEvent<HTMLElement>) => {
    if (editing !== null) {
      if (e.key === 'Escape') {
        e.preventDefault()
        cancelEdit(true)
      }
      return
    }

    const targetEl = e.target as HTMLElement | null
    if (
      targetEl &&
      (targetEl.tagName === 'INPUT' || targetEl.tagName === 'TEXTAREA')
    ) {
      return
    }

    if (e.key === 'Tab') {
      e.preventDefault()
      if (!isLocked && !isMutating) startAddChild(selectedMeta)
      return
    }

    if (e.key === 'Enter') {
      if (targetEl?.closest('button')) return
      e.preventDefault()
      if (!isLocked && !isMutating) startAddSibling(selectedMeta)
      return
    }

    if (e.key === 'F2') {
      e.preventDefault()
      if (!isLocked && !isMutating) startRename(selectedMeta)
    }
  }

  const handleExportSvg = () => {
    const svgEl = svgRef.current
    if (!svgEl) return
    const serializer = new XMLSerializer()
    const source = serializer.serializeToString(svgEl)
    const blob = new Blob([source], { type: 'image/svg+xml;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `${project.code || 'project'}-mindmap.svg`
    anchor.click()
    URL.revokeObjectURL(url)
  }

  return {
    handleSvgClick,
    handleSvgDoubleClickCapture,
    handleCanvasKeyDown,
    handleExportSvg,
  }
}
