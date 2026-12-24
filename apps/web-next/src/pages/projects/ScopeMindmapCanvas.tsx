import { Button, Card, HStack, Icon, Text, VStack } from '@astryxdesign/core'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { ArrowsPointingInIcon } from '@heroicons/react/24/outline'
import { useMemo, useState } from 'react'
import type { ProjectDetail } from '../../api/client'
import { ScopeMindmapWorkspace } from './ScopeMindmapWorkspace'
import { type MindmapTreeActions, styles } from './scopeMindmapCanvasShared'
import type { MindmapMode } from './scopeMindmapModel'
import {
  buildScopeTree,
  type ScopeNode,
  type ScopeTreeTotals,
} from './scopeTreeModel'

export function ScopeMindmapCanvas({
  project,
  nodes,
  totals,
  treeActions,
  compact = false,
  readOnly = false,
}: {
  project: ProjectDetail
  nodes?: readonly ScopeNode[]
  totals?: ScopeTreeTotals
  treeActions?: MindmapTreeActions
  compact?: boolean
  /** 对客演示：画布只读，隐藏编辑类入口。 */
  readOnly?: boolean
}) {
  const fallbackTree = useMemo(
    () => (nodes && totals ? null : buildScopeTree({ project })),
    [nodes, totals, project],
  )
  const resolvedNodes = nodes ?? fallbackTree?.nodes ?? []
  const resolvedTotals = totals ??
    fallbackTree?.totals ?? {
      hours: 0,
      features: 0,
      pages: 0,
      drafts: 0,
      backendFeatures: 0,
    }

  const [mode, setMode] = useState<MindmapMode>('page')
  const [keyword, setKeyword] = useState('')
  const [expandLevel, setExpandLevel] = useState<number>(-1)
  const [selectedNodeId, setSelectedNodeId] = useState<string>('root')
  const [fullscreenOpen, setFullscreenOpen] = useState(false)
  const [isWorkspaceEditing, setIsWorkspaceEditing] = useState(false)

  const [lastProjectId, setLastProjectId] = useState(project.id)
  if (lastProjectId !== project.id) {
    setLastProjectId(project.id)
    setSelectedNodeId('root')
    setKeyword('')
    setFullscreenOpen(false)
    setIsWorkspaceEditing(false)
  }

  const collapseLevel = mode === 'page' ? 2 : 1
  const handleModeChange = (nextMode: MindmapMode) => {
    setMode(nextMode)
    setExpandLevel((prev) => (prev === -1 ? -1 : nextMode === 'page' ? 2 : 1))
  }

  const handleToggleExpandLevel = () => {
    setExpandLevel((prev) => (prev === -1 ? collapseLevel : -1))
  }

  const handleForceExpandAll = () => {
    setExpandLevel(-1)
  }

  const handleFullscreenOpenChange = (nextOpen: boolean) => {
    setIsWorkspaceEditing(false)
    setFullscreenOpen(nextOpen)
  }

  return (
    <VStack gap={0} xstyle={styles.rootFill}>
      {fullscreenOpen ? (
        <Card padding={4}>
          <HStack gap={2} wrap="wrap" vAlign="center" hAlign="between">
            <Text type="supporting">
              已在全屏编辑窗口中打开「{project.name}」需求思维导图
            </Text>
            <Button
              label="返回画布"
              size="sm"
              variant="secondary"
              icon={<Icon icon={ArrowsPointingInIcon} size="sm" />}
              onClick={() => handleFullscreenOpenChange(false)}
            />
          </HStack>
        </Card>
      ) : (
        <ScopeMindmapWorkspace
          project={project}
          sourceNodes={resolvedNodes}
          totalFeaturesCount={resolvedTotals.features}
          treeActions={treeActions}
          compact={compact}
          isFullscreen={false}
          mode={mode}
          onModeChange={handleModeChange}
          keyword={keyword}
          onKeywordChange={setKeyword}
          expandLevel={expandLevel}
          onToggleExpandLevel={handleToggleExpandLevel}
          onForceExpandAll={handleForceExpandAll}
          selectedNodeId={selectedNodeId}
          onSelectedNodeIdChange={setSelectedNodeId}
          onEditingActiveChange={setIsWorkspaceEditing}
          onOpenFullscreen={() => handleFullscreenOpenChange(true)}
          readOnly={readOnly}
        />
      )}

      <Dialog
        isOpen={fullscreenOpen}
        onOpenChange={handleFullscreenOpenChange}
        purpose={isWorkspaceEditing ? 'required' : 'info'}
        padding={4}
        width="96vw"
        maxHeight="92dvh"
      >
        <VStack gap={3}>
          <DialogHeader
            title={`${project.name} · 全屏脑图编辑`}
            subtitle="支持按页面与业务模块双视角查看（Tab 新增下级 · Enter 新增同级 · 双击/F2 重命名 · 滚轮缩放拖拽）"
            onOpenChange={handleFullscreenOpenChange}
          />
          {fullscreenOpen && (
            <ScopeMindmapWorkspace
              project={project}
              sourceNodes={resolvedNodes}
              totalFeaturesCount={resolvedTotals.features}
              treeActions={treeActions}
              compact={compact}
              isFullscreen
              mode={mode}
              onModeChange={handleModeChange}
              keyword={keyword}
              onKeywordChange={setKeyword}
              expandLevel={expandLevel}
              onToggleExpandLevel={handleToggleExpandLevel}
              onForceExpandAll={handleForceExpandAll}
              selectedNodeId={selectedNodeId}
              onSelectedNodeIdChange={setSelectedNodeId}
              onEditingActiveChange={setIsWorkspaceEditing}
              onCloseFullscreen={() => handleFullscreenOpenChange(false)}
              readOnly={readOnly}
            />
          )}
        </VStack>
      </Dialog>
    </VStack>
  )
}
