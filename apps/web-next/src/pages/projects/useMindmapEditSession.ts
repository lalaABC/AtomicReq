import type { RefObject } from 'react'
import {
  type CompositionEvent,
  type KeyboardEvent,
  useCallback,
  useEffect,
  useRef,
  useState,
} from 'react'
import type { ProjectDetail } from '../../api/client'
import type { EditingState, EditorRect } from './scopeMindmapCanvasShared'

type CommitCreateFn = (
  activeEditing: Extract<EditingState, { mode: 'create' }>,
  trimmed: string,
) => Promise<void>

type CommitRenameFn = (
  activeEditing: Extract<EditingState, { mode: 'rename' }>,
  trimmed: string,
) => Promise<void>

type UseMindmapEditSessionParams = {
  project: ProjectDetail
  expandLevel: number
  onForceExpandAll: () => void
  onEditingActiveChange: (active: boolean) => void
  svgWrapperRef: RefObject<HTMLElement | null>
  svgRef: RefObject<SVGSVGElement | null>
  idToPathMapRef: RefObject<Map<string, string>>
  containerRef: RefObject<HTMLElement | null>
  editorInputRef: RefObject<HTMLInputElement | null>
  editingRef: RefObject<EditingState | null>
  draftTextRef: RefObject<string>
  isSubmittingRef: RefObject<boolean>
  commitCreate: CommitCreateFn
  commitRename: CommitRenameFn
}

/** 节点行内编辑器（新增/重命名）的草稿状态机与提交编排。 */
export function useMindmapEditSession({
  project,
  expandLevel,
  onForceExpandAll,
  onEditingActiveChange,
  svgWrapperRef,
  svgRef,
  idToPathMapRef,
  containerRef,
  editorInputRef,
  editingRef,
  draftTextRef,
  isSubmittingRef,
  commitCreate,
  commitRename,
}: UseMindmapEditSessionParams) {
  const [editing, setEditing] = useState<EditingState | null>(null)
  const [editorRect, setEditorRect] = useState<EditorRect | null>(null)
  const [draftText, setDraftText] = useState('')
  const [isMutating, setIsMutating] = useState(false)
  const [actionError, setActionError] = useState<string | null>(null)

  const [lastProjectId, setLastProjectId] = useState(project.id)
  if (lastProjectId !== project.id) {
    setLastProjectId(project.id)
    setEditing(null)
    setEditorRect(null)
    setDraftText('')
    setActionError(null)
  }

  const editCounterRef = useRef(0)
  const isComposingRef = useRef(false)
  const isCancellingRef = useRef(false)

  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，editingRef 是外部传入的稳定 ref
  useEffect(() => {
    editingRef.current = editing
    onEditingActiveChange(editing !== null)
  }, [editing, onEditingActiveChange])

  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，draftTextRef 是外部传入的稳定 ref
  useEffect(() => {
    draftTextRef.current = draftText
  }, [draftText])

  // biome-ignore lint/correctness/useExhaustiveDependencies: 依赖数组保持拆分前原样，svg/svg/idToPath 均为外部传入的稳定 ref
  const syncEditorRect = useCallback(
    (editKey: number, nodeId: string, isLiveSync = false): boolean => {
      const wrapperEl = svgWrapperRef.current
      const svgEl = svgRef.current
      if (!wrapperEl || !svgEl) return false
      const path = idToPathMapRef.current.get(nodeId)
      if (!path) return false
      const escapedPath =
        typeof CSS !== 'undefined' && typeof CSS.escape === 'function'
          ? CSS.escape(path)
          : path.replace(/"/g, '\\"')
      const nodeEl = svgEl.querySelector(
        `g.markmap-node[data-path="${escapedPath}"]`,
      )
      if (!nodeEl) return false

      const textEl = nodeEl.querySelector('foreignObject') ?? nodeEl
      const textRect = textEl.getBoundingClientRect()
      const wrapperRect = wrapperEl.getBoundingClientRect()
      if (wrapperRect.width <= 0 || wrapperRect.height <= 0) return false

      const minWidth = 180
      const maxWidth = Math.max(minWidth, wrapperRect.width - 24)
      const width = Math.min(Math.max(textRect.width + 24, minWidth), maxWidth)
      const inputHeight = 28
      const rawLeft = textRect.left - wrapperRect.left - 6
      const rawTop =
        textRect.top - wrapperRect.top + (textRect.height - inputHeight) / 2

      const left = isLiveSync
        ? rawLeft
        : Math.max(8, Math.min(rawLeft, wrapperRect.width - width - 8))
      const top = isLiveSync
        ? rawTop
        : Math.max(8, Math.min(rawTop, wrapperRect.height - inputHeight - 8))

      setEditorRect((prev) => {
        if (
          prev &&
          prev.editKey === editKey &&
          Math.abs(prev.left - left) < 0.5 &&
          Math.abs(prev.top - top) < 0.5 &&
          Math.abs(prev.width - width) < 0.5
        ) {
          return prev
        }
        return { editKey, left, top, width }
      })
      return true
    },
    [],
  )

  const refocusContainer = () => {
    requestAnimationFrame(() => {
      containerRef.current?.focus({ preventScroll: true })
    })
  }

  const nextEditKey = () => {
    editCounterRef.current += 1
    return editCounterRef.current
  }

  const beginCreateState = (
    next: Omit<Extract<EditingState, { mode: 'create' }>, 'editKey'>,
  ) => {
    setActionError(null)
    setEditorRect(null)
    setDraftText('')
    draftTextRef.current = ''
    if (expandLevel !== -1) onForceExpandAll()
    const nextEditing: EditingState = { editKey: nextEditKey(), ...next }
    editingRef.current = nextEditing
    setEditing(nextEditing)
  }

  const cancelEdit = (shouldRefocus = true) => {
    if (isSubmittingRef.current) return
    isCancellingRef.current = true
    editingRef.current = null
    setEditing(null)
    setEditorRect(null)
    setDraftText('')
    draftTextRef.current = ''
    if (shouldRefocus) refocusContainer()
    requestAnimationFrame(() => {
      isCancellingRef.current = false
    })
  }

  const commitEdit = async (shouldRefocus = true) => {
    const activeEditing = editingRef.current
    if (!activeEditing || isSubmittingRef.current) return
    const trimmed = draftTextRef.current.trim()

    if (!trimmed) {
      cancelEdit(shouldRefocus)
      return
    }
    if (
      activeEditing.mode === 'rename' &&
      trimmed === activeEditing.originalName
    ) {
      cancelEdit(shouldRefocus)
      return
    }

    isSubmittingRef.current = true
    setIsMutating(true)
    setActionError(null)

    try {
      if (activeEditing.mode === 'create') {
        await commitCreate(activeEditing, trimmed)
      } else {
        await commitRename(activeEditing, trimmed)
      }

      editingRef.current = null
      setEditing(null)
      setEditorRect(null)
      setDraftText('')
      draftTextRef.current = ''
      if (shouldRefocus) refocusContainer()
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : '保存脑图节点失败，请重试。',
      )
      requestAnimationFrame(() => {
        editorInputRef.current?.focus({ preventScroll: true })
      })
    } finally {
      isSubmittingRef.current = false
      setIsMutating(false)
    }
  }

  const handleInputCompositionStart = (
    _e: CompositionEvent<HTMLInputElement>,
  ) => {
    isComposingRef.current = true
  }

  const handleInputCompositionEnd = (
    _e: CompositionEvent<HTMLInputElement>,
  ) => {
    isComposingRef.current = false
  }

  const handleInputKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    const composing =
      isComposingRef.current || e.nativeEvent.isComposing || e.keyCode === 229
    if (e.key === 'Enter') {
      if (composing) return
      e.preventDefault()
      e.stopPropagation()
      void commitEdit(true)
      return
    }
    if (e.key === 'Escape') {
      e.preventDefault()
      e.stopPropagation()
      cancelEdit(true)
      return
    }
    if (e.key === 'Tab') {
      e.preventDefault()
      e.stopPropagation()
    }
  }

  const handleInputBlur = () => {
    if (
      !editingRef.current ||
      isSubmittingRef.current ||
      isCancellingRef.current
    ) {
      return
    }
    const trimmed = draftTextRef.current.trim()
    if (!trimmed) {
      cancelEdit(false)
      return
    }
    if (
      editingRef.current.mode === 'rename' &&
      trimmed === editingRef.current.originalName
    ) {
      cancelEdit(false)
      return
    }
    void commitEdit(false)
  }

  return {
    editing,
    editorRect,
    draftText,
    isMutating,
    actionError,
    setEditing,
    setActionError,
    setEditorRect,
    setDraftText,
    draftTextRef,
    syncEditorRect,
    nextEditKey,
    beginCreateState,
    cancelEdit,
    commitEdit,
    handleInputCompositionStart,
    handleInputCompositionEnd,
    handleInputKeyDown,
    handleInputBlur,
  }
}
