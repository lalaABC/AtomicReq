import type {
  EditingState,
  MindmapTreeActions,
} from './scopeMindmapCanvasShared'
import type { MindmapMode, MindmapNodeMeta } from './scopeMindmapModel'

type UseMindmapEditActionsParams = {
  isLocked: boolean
  mode: MindmapMode
  treeActions?: MindmapTreeActions
  isMutating: boolean
  setActionError: (error: string | null) => void
  setEditorRect: (rect: null) => void
  setDraftText: (text: string) => void
  draftTextRef: { current: string }
  editingRef: { current: EditingState | null }
  setEditing: (editing: EditingState | null) => void
  nextEditKey: () => number
  beginCreateState: (
    next: Omit<Extract<EditingState, { mode: 'create' }>, 'editKey'>,
  ) => void
}

/** 依据目标节点类型决定「新增下级 / 新增同级 / 重命名」编辑器的初始草稿。 */
export function useMindmapEditActions({
  isLocked,
  mode,
  treeActions,
  isMutating,
  setActionError,
  setEditorRect,
  setDraftText,
  draftTextRef,
  editingRef,
  setEditing,
  nextEditKey,
  beginCreateState,
}: UseMindmapEditActionsParams) {
  const startAddChild = (target: MindmapNodeMeta) => {
    if (isLocked || isMutating) return

    if (target.kind === 'root' || target.kind === 'channel') {
      const channel = target.channel ?? 'admin'
      if (channel === 'backend') {
        beginCreateState({
          mode: 'create',
          createKind: 'feature',
          contextLabel: '在「后端能力」下新增后端功能',
          placeholder: '输入后端能力名称…',
          channel: 'backend',
          moduleName: '核心业务模块',
          draftPlacement: { relation: 'child', anchorNodeId: target.id },
        })
        return
      }
      if (treeActions) {
        beginCreateState({
          mode: 'create',
          createKind: 'page',
          contextLabel:
            mode === 'module'
              ? '新增业务模块与页面'
              : `在「${target.label}」下新增页面`,
          placeholder: mode === 'module' ? '输入模块名称…' : '输入页面名称…',
          channel,
          moduleName: '核心业务模块',
          useInputAsModule: mode === 'module',
          draftPlacement: { relation: 'child', anchorNodeId: target.id },
        })
        return
      }
      beginCreateState({
        mode: 'create',
        createKind: 'feature',
        contextLabel: `在「${target.label}」下新增功能`,
        placeholder: '输入功能名称…',
        channel,
        moduleName: '核心业务模块',
        draftPlacement: { relation: 'child', anchorNodeId: target.id },
      })
      return
    }

    if (target.kind === 'module') {
      if (treeActions) {
        beginCreateState({
          mode: 'create',
          createKind: 'page',
          contextLabel: `在「${target.label}」下新增页面`,
          placeholder: '输入页面名称…',
          channel: 'admin',
          moduleName: target.moduleName ?? target.label,
          draftPlacement: { relation: 'child', anchorNodeId: target.id },
        })
        return
      }
      beginCreateState({
        mode: 'create',
        createKind: 'feature',
        contextLabel: `在「${target.label}」下新增功能`,
        placeholder: '输入功能名称…',
        channel: 'admin',
        moduleName: target.moduleName ?? target.label,
        draftPlacement: { relation: 'child', anchorNodeId: target.id },
      })
      return
    }

    if (target.kind === 'page') {
      beginCreateState({
        mode: 'create',
        createKind: 'feature',
        contextLabel: `在「${target.label}」下新增功能点`,
        placeholder: '输入功能名称…',
        channel: target.channel ?? 'admin',
        moduleName: target.moduleName || '核心业务模块',
        pageName: target.pageName ?? target.label,
        draftPlacement: { relation: 'child', anchorNodeId: target.id },
      })
      return
    }

    if (target.kind === 'block') {
      beginCreateState({
        mode: 'create',
        createKind: 'feature',
        contextLabel: `在「${target.label}」下新增功能点`,
        placeholder: '输入功能名称…',
        channel: target.channel ?? 'admin',
        moduleName: target.moduleName || '核心业务模块',
        pageName: target.pageName,
        blockName: target.blockName ?? target.label,
        draftPlacement: { relation: 'child', anchorNodeId: target.id },
      })
      return
    }

    if (target.kind === 'backendModule' || target.kind === 'backend') {
      beginCreateState({
        mode: 'create',
        createKind: 'feature',
        contextLabel: `在「${target.moduleName ?? target.label}」下新增后端能力`,
        placeholder: '输入后端能力名称…',
        channel: 'backend',
        moduleName: target.moduleName ?? target.label,
        draftPlacement: { relation: 'child', anchorNodeId: target.id },
      })
      return
    }

    beginCreateState({
      mode: 'create',
      createKind: 'feature',
      contextLabel: `在「${target.pageName ?? '当前页'}」新增同级功能点`,
      placeholder: '输入功能名称…',
      channel: target.channel,
      moduleName: target.moduleName,
      pageName: target.pageName,
      blockName: target.blockName,
      draftPlacement: { relation: 'child', anchorNodeId: target.id },
    })
  }

  const startAddSibling = (target: MindmapNodeMeta) => {
    if (isLocked || isMutating) return

    if (target.kind === 'root' || target.kind === 'channel') {
      startAddChild(target)
      return
    }

    if (target.kind === 'page' && treeActions) {
      const ch =
        target.channel && target.channel !== 'backend'
          ? target.channel
          : 'admin'
      beginCreateState({
        mode: 'create',
        createKind: 'page',
        contextLabel: '新增同级页面',
        placeholder: '输入页面名称…',
        channel: ch,
        moduleName: target.moduleName || '核心业务模块',
        draftPlacement: { relation: 'sibling', anchorNodeId: target.id },
      })
      return
    }

    if (target.kind === 'module' && treeActions) {
      beginCreateState({
        mode: 'create',
        createKind: 'page',
        contextLabel: '新增业务模块与页面',
        placeholder: '输入模块名称…',
        channel: 'admin',
        useInputAsModule: true,
        draftPlacement: { relation: 'sibling', anchorNodeId: target.id },
      })
      return
    }

    if (target.kind === 'backendModule' || target.kind === 'backend') {
      beginCreateState({
        mode: 'create',
        createKind: 'feature',
        contextLabel: '新增后端能力',
        placeholder: '输入后端能力名称…',
        channel: 'backend',
        moduleName: target.moduleName || '后端能力',
        draftPlacement: { relation: 'sibling', anchorNodeId: target.id },
      })
      return
    }

    if (target.kind === 'block') {
      beginCreateState({
        mode: 'create',
        createKind: 'feature',
        contextLabel: `在「${target.pageName ?? '当前页'}」新增功能点`,
        placeholder: '输入功能名称…',
        channel: target.channel ?? 'admin',
        moduleName: target.moduleName || '核心业务模块',
        pageName: target.pageName,
        draftPlacement: { relation: 'sibling', anchorNodeId: target.id },
      })
      return
    }

    beginCreateState({
      mode: 'create',
      createKind: 'feature',
      contextLabel: `新增「${target.label}」的同级功能点`,
      placeholder: '输入功能名称…',
      channel: target.channel,
      moduleName: target.moduleName,
      pageName: target.pageName,
      blockName: target.blockName,
      draftPlacement: { relation: 'sibling', anchorNodeId: target.id },
    })
  }

  const startRename = (target: MindmapNodeMeta) => {
    if (isLocked || isMutating || !target.canRename) return
    setActionError(null)
    setEditorRect(null)
    setDraftText(target.label)
    draftTextRef.current = target.label
    const nextEditing: EditingState = {
      editKey: nextEditKey(),
      mode: 'rename',
      targetNodeId: target.id,
      targetKind: target.kind,
      contextLabel: `重命名「${target.label}」`,
      placeholder: '输入新名称…',
      originalName: target.label,
      channel: target.channel,
      moduleName: target.moduleName,
      pageInfo: target.pageInfo,
      requirement: target.feature?.requirement,
      affectedRequirements: target.affectedRequirements,
    }
    editingRef.current = nextEditing
    setEditing(nextEditing)
  }

  return { startAddChild, startAddSibling, startRename }
}
