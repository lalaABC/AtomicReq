import {
  Banner,
  EmptyState,
  HStack,
  Spinner,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import type { Markmap } from 'markmap-view'
import { useEffect, useMemo, useRef } from 'react'
import type { ProjectDetail } from '../../api/client'
import { ScopeMindmapTopBar } from './ScopeMindmapTopBar'
import {
  type EditingState,
  type MindmapTreeActions,
  type PathNodeEntry,
  styles,
} from './scopeMindmapCanvasShared'
import {
  buildUnifiedMindmapMarkdown,
  type DraftPlacement,
  type MindmapMode,
  type MindmapNodeMeta,
} from './scopeMindmapModel'
import {
  collectScopeFeatures,
  filterScopeTree,
  type ScopeNode,
} from './scopeTreeModel'
import { useMarkmapStage } from './useMarkmapStage'
import { useMindmapCanvasHandlers } from './useMindmapCanvasHandlers'
import { useMindmapCommit } from './useMindmapCommit'
import { useMindmapEditActions } from './useMindmapEditActions'
import { useMindmapEditorSync } from './useMindmapEditorSync'
import { useMindmapEditSession } from './useMindmapEditSession'

export type ScopeMindmapWorkspaceProps = {
  project: ProjectDetail
  sourceNodes: readonly ScopeNode[]
  totalFeaturesCount: number
  treeActions?: MindmapTreeActions
  compact: boolean
  isFullscreen: boolean
  mode: MindmapMode
  onModeChange: (mode: MindmapMode) => void
  keyword: string
  onKeywordChange: (keyword: string) => void
  expandLevel: number
  onToggleExpandLevel: () => void
  onForceExpandAll: () => void
  selectedNodeId: string
  onSelectedNodeIdChange: (id: string) => void
  onEditingActiveChange: (active: boolean) => void
  onOpenFullscreen?: () => void
  onCloseFullscreen?: () => void
  /** 对客演示：只读，禁止改名/新增节点。 */
  readOnly?: boolean
}

export function ScopeMindmapWorkspace({
  project,
  sourceNodes,
  totalFeaturesCount,
  treeActions,
  compact,
  isFullscreen,
  mode,
  onModeChange,
  keyword,
  onKeywordChange,
  expandLevel,
  onToggleExpandLevel,
  onForceExpandAll,
  selectedNodeId,
  onSelectedNodeIdChange,
  onEditingActiveChange,
  onOpenFullscreen,
  onCloseFullscreen,
  readOnly = false,
}: ScopeMindmapWorkspaceProps) {
  const containerRef = useRef<HTMLElement | null>(null)
  const svgWrapperRef = useRef<HTMLElement | null>(null)
  const svgRef = useRef<SVGSVGElement | null>(null)
  const editorInputRef = useRef<HTMLInputElement | null>(null)
  const mmRef = useRef<Markmap | null>(null)
  const pathMapRef = useRef<Map<string, PathNodeEntry>>(new Map())
  const idToPathMapRef = useRef<Map<string, string>>(new Map())
  const selectedNodeIdRef = useRef<string>(selectedNodeId)
  const editingRef = useRef<EditingState | null>(null)
  const draftTextRef = useRef('')
  const isSubmittingRef = useRef(false)

  useEffect(() => {
    selectedNodeIdRef.current = selectedNodeId
  }, [selectedNodeId])

  const { commitCreate, commitRename } = useMindmapCommit({
    project,
    mode,
    treeActions,
    selectedNodeIdRef,
    onSelectedNodeIdChange,
  })

  const isLocked = project.revision_locked || Boolean(readOnly)

  const session = useMindmapEditSession({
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
  })

  const { editing, editorRect, draftText, isMutating, actionError } = session

  const filteredNodes = useMemo(
    () =>
      keyword.trim() ? filterScopeTree(sourceNodes, { keyword }) : sourceNodes,
    [sourceNodes, keyword],
  )
  const visibleFeaturesCount = useMemo(
    () => collectScopeFeatures(filteredNodes).length,
    [filteredNodes],
  )

  const hasSearchMiss = keyword.trim() !== '' && filteredNodes.length === 0

  const draftPlacement: DraftPlacement | null =
    editing?.mode === 'create' ? editing.draftPlacement : null

  const { markdown, lineMetaMap, metaById } = useMemo(
    () =>
      buildUnifiedMindmapMarkdown({
        projectName: project.name,
        nodes: filteredNodes,
        totalFeaturesCount: keyword.trim()
          ? visibleFeaturesCount
          : totalFeaturesCount,
        mode,
        draftPlacement,
      }),
    [
      project.name,
      filteredNodes,
      keyword,
      visibleFeaturesCount,
      totalFeaturesCount,
      mode,
      draftPlacement,
    ],
  )

  const selectedMeta: MindmapNodeMeta = metaById.get(selectedNodeId) ??
    metaById.get('root') ?? {
      id: 'root',
      kind: 'root',
      label: project.name,
      level: 0,
      affectedRequirements: [],
      canRename: false,
    }

  const showFullControls = !compact || isFullscreen

  const { startAddChild, startAddSibling, startRename } = useMindmapEditActions(
    {
      isLocked,
      mode,
      treeActions,
      isMutating: session.isMutating,
      setActionError: session.setActionError,
      setEditorRect: session.setEditorRect,
      setDraftText: session.setDraftText,
      draftTextRef,
      editingRef,
      setEditing: session.setEditing,
      nextEditKey: session.nextEditKey,
      beginCreateState: session.beginCreateState,
    },
  )

  useMarkmapStage({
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
    syncEditorRect: session.syncEditorRect,
    svgWrapperRef,
    svgRef,
    mmRef,
    pathMapRef,
    idToPathMapRef,
  })

  useMindmapEditorSync({
    editing,
    editorRect,
    syncEditorRect: session.syncEditorRect,
    svgWrapperRef,
    mmRef,
    pathMapRef,
    idToPathMapRef,
    editorInputRef,
  })

  const {
    handleSvgClick,
    handleSvgDoubleClickCapture,
    handleCanvasKeyDown,
    handleExportSvg,
  } = useMindmapCanvasHandlers({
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
    cancelEdit: session.cancelEdit,
  })

  const canRenameSelected = !isLocked && !isMutating && selectedMeta.canRename

  return (
    <VStack gap={0} xstyle={styles.rootFill}>
      <ScopeMindmapTopBar
        project={project}
        readOnly={readOnly}
        visibleFeaturesCount={visibleFeaturesCount}
        totalFeaturesCount={totalFeaturesCount}
        mode={mode}
        onModeChange={onModeChange}
        keyword={keyword}
        onKeywordChange={onKeywordChange}
        showFullControls={showFullControls}
        compact={compact}
        isFullscreen={isFullscreen}
        isLocked={isLocked}
        canRenameSelected={canRenameSelected}
        selectedMeta={selectedMeta}
        onStartRename={startRename}
        mmRef={mmRef}
        expandLevel={expandLevel}
        onToggleExpandLevel={onToggleExpandLevel}
        onExportSvg={handleExportSvg}
        onOpenFullscreen={onOpenFullscreen}
        onCloseFullscreen={onCloseFullscreen}
      />

      {actionError && (
        <HStack paddingInline={4} paddingBlock={2}>
          <Banner
            status="error"
            title="脑图节点保存失败"
            description={actionError}
          />
        </HStack>
      )}

      {hasSearchMiss ? (
        <HStack hAlign="center" vAlign="center" style={{ flex: 1 }}>
          <EmptyState
            title="没有匹配的功能节点"
            description="请清空搜索词或先在功能清单中加入功能。"
          />
        </HStack>
      ) : (
        <VStack
          ref={containerRef}
          tabIndex={0}
          gap={0}
          xstyle={styles.canvasShell}
          onKeyDown={handleCanvasKeyDown}
          aria-label="可编辑项目需求思维导图画布"
        >
          <StackItem ref={svgWrapperRef} xstyle={styles.svgStage}>
            {/* biome-ignore lint/a11y/useKeyWithClickEvents: 点击选中节点的键盘等效由外层可聚焦容器提供 */}
            <svg
              ref={svgRef}
              onClick={handleSvgClick}
              onDoubleClickCapture={handleSvgDoubleClickCapture}
              style={{
                width: '100%',
                height: isFullscreen ? '74dvh' : '100%',
                display: 'block',
              }}
            />

            {editing &&
              editorRect &&
              editorRect.editKey === editing.editKey && (
                <StackItem
                  xstyle={styles.floatingEditor}
                  style={{
                    left: editorRect.left,
                    top: editorRect.top,
                    width: editorRect.width,
                  }}
                  onClick={(e) => e.stopPropagation()}
                  onDoubleClick={(e) => e.stopPropagation()}
                >
                  <TextInput
                    key={editing.editKey}
                    ref={editorInputRef}
                    label={editing.contextLabel}
                    isLabelHidden
                    size="sm"
                    width="100%"
                    value={draftText}
                    onChange={(value) => {
                      draftTextRef.current = value
                      session.setDraftText(value)
                    }}
                    placeholder={editing.placeholder}
                    controlXstyle={styles.floatingEditorControl}
                    hasAutoFocus
                    isReadOnly={isMutating}
                    isLoading={isMutating}
                    onBlur={session.handleInputBlur}
                    onCompositionStart={session.handleInputCompositionStart}
                    onCompositionEnd={session.handleInputCompositionEnd}
                    onKeyDown={session.handleInputKeyDown}
                  />
                </StackItem>
              )}
          </StackItem>

          <HStack
            gap={2}
            wrap="wrap"
            vAlign="center"
            hAlign="between"
            xstyle={styles.hintFooter}
          >
            <HStack gap={2} wrap="wrap" vAlign="center">
              <Text type="supporting">当前选中：{selectedMeta.label}</Text>
              <Text type="supporting">
                点击选中 · Tab 新增下级 · Enter 新增同级 · 双击/F2 重命名 ·
                滚轮缩放/拖拽平移
              </Text>
            </HStack>
            {isMutating && (
              <HStack gap={1} vAlign="center">
                <Spinner size="sm" />
                <Text type="supporting">正在同步…</Text>
              </HStack>
            )}
          </HStack>
        </VStack>
      )}
    </VStack>
  )
}
