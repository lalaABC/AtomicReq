import type { TableColumn } from '@astryxdesign/core'
import {
  Button,
  Card,
  EmptyState,
  HStack,
  pixel,
  proportional,
  StatusDot,
  Table,
  Text,
  useTableTreeData,
  useTableTreeState,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { type ReactNode, useEffect, useMemo, useRef, useState } from 'react'
import type { AssemblyCandidate } from '../../api/client'
import { candidateTitle as candidateTitleOf } from './agent-panel/helpers'
import { RejectCandidateDialog } from './agent-panel/RejectCandidateDialog'
import { NewPageDialog } from './NewPageDialog'
import { formatHours, isEstimatePending } from './projectMeta'
import { ScopeExcelTable } from './ScopeExcelTable'
import { ScopeTreeActionCell } from './scope-tree-panel/ScopeTreeActionCell'
import { ScopeTreeFilterBar } from './scope-tree-panel/ScopeTreeFilterBar'
import { ScopeTreePageDialog } from './scope-tree-panel/ScopeTreePageDialog'
import { ScopeTreeStructureCell } from './scope-tree-panel/ScopeTreeStructureCell'
import { treeStyles } from './scope-tree-panel/styles'
import { collectGroupIds, summarize } from './scope-tree-panel/summary'
import type {
  ScopeTreeCorrections,
  ScopeTreePlanning,
  ScopeTreeRequirementActions,
  ScopeTreeReview,
} from './scope-tree-panel/types'
import {
  filterScopeTree,
  hasActiveScopeFilters,
  type ScopeFeatureRow,
  type ScopeNode,
  type ScopeTreeFilters,
  type ScopeTreeTotals,
} from './scopeTreeModel'

type Props = {
  nodes: ScopeNode[]
  totals: ScopeTreeTotals
  locked: boolean
  onOpenRequirement: (id: string) => void
  corrections?: ScopeTreeCorrections
  planning?: ScopeTreePlanning
  review?: ScopeTreeReview
  requirementActions?: ScopeTreeRequirementActions
  onAddGreenfield?: () => void
  /** 对客演示：隐藏来源标签与来源筛选，客户看不到「标准复用/库外共创」。 */
  hideOrigin?: boolean
  /** 对客演示：隐藏内部质检文案、草稿行、草稿操作，清单只展示已确认功能。 */
  demoMode?: boolean
  /** 入口自定义空态：AI 面板用它保留「本轮没有可用候选」的引导。 */
  emptyState?: { title: string; description: string; actions?: ReactNode }
}

export function ScopeTreePanel({
  nodes,
  totals,
  locked,
  onOpenRequirement,
  corrections,
  planning,
  review,
  requirementActions,
  onAddGreenfield,
  hideOrigin = false,
  demoMode = false,
  emptyState,
}: Props) {
  const [filters, setFilters] = useState<ScopeTreeFilters>({
    keyword: '',
    status: 'all',
    origin: 'all',
    channel: 'all',
    layer: 'all',
  })
  const [addPageOpen, setAddPageOpen] = useState(false)
  const [viewMode, setViewMode] = useState<'excel' | 'tree'>('excel')
  const [pageDialogRow, setPageDialogRow] = useState<ScopeFeatureRow | null>(
    null,
  )
  const [pageDraftName, setPageDraftName] = useState('')
  // 跳过草稿确认弹窗：可勾选「本期明确不做」沉淀范围红线。
  const [rejectCandidate, setRejectCandidate] =
    useState<AssemblyCandidate | null>(null)

  const visibleNodes = useMemo(
    () => filterScopeTree(nodes, filters),
    [nodes, filters],
  )
  const visible = useMemo(() => summarize(visibleNodes), [visibleNodes])
  const active = hasActiveScopeFilters(filters)

  const groupIds = useMemo(() => collectGroupIds(visibleNodes), [visibleNodes])
  const [expandedIds, setExpandedIds] = useState<ReadonlySet<string>>(
    () => new Set(groupIds),
  )
  const knownGroupIdsRef = useRef<Set<string>>(new Set(groupIds))

  useEffect(() => {
    const fresh = groupIds.filter((id) => !knownGroupIdsRef.current.has(id))
    if (fresh.length === 0) return
    groupIds.forEach((id) => {
      knownGroupIdsRef.current.add(id)
    })
    setExpandedIds((current) => new Set([...current, ...fresh]))
  }, [groupIds])

  const treeState = useTableTreeState<ScopeNode>({
    data: visibleNodes,
    idKey: 'id',
    expandedIds,
    onExpandedIdsChange: setExpandedIds,
    indent: 'sm',
  })
  const tree = useTableTreeData<ScopeNode>({
    ...treeState.treeConfig,
    hasRowClickExpansion: true,
  })

  const openPageDialog = (row: ScopeFeatureRow) => {
    setPageDraftName('')
    setPageDialogRow(row)
  }

  // 结构列已经带页面编号、实现层与前后端闭环信息，不再单开一列：
  // 工作台画布宽度有限，多一列会把「操作」推到视口外。
  const actionColumnWidth = planning ? 256 : 120

  const columns: TableColumn<ScopeNode>[] = [
    {
      key: 'structure',
      header: '端 / 模块 / 页面与功能结构',
      width: proportional(1, { minWidth: 180 }),
      resizable: false,
      renderCell: (node) => (
        <ScopeTreeStructureCell
          node={node}
          demoMode={demoMode}
          hideOrigin={hideOrigin}
          onOpenRequirement={onOpenRequirement}
        />
      ),
    },
    {
      key: 'hours',
      header: '工时',
      width: pixel(68),
      align: 'end',
      resizable: false,
      renderCell: (node) =>
        isEstimatePending(node.feature?.requirement) ? (
          <Text type="supporting">{demoMode ? '—' : '待审查评估'}</Text>
        ) : (
          <Text type="body" hasTabularNumbers>
            {formatHours(node.hours)}
          </Text>
        ),
    },
    ...(hideOrigin
      ? []
      : [
          {
            key: 'actions',
            header: '操作',
            width: pixel(actionColumnWidth),
            align: 'end' as const,
            resizable: false,
            renderCell: (node: ScopeNode) => (
              <ScopeTreeActionCell
                node={node}
                locked={locked}
                demoMode={demoMode}
                corrections={corrections}
                planning={planning}
                review={review}
                requirementActions={requirementActions}
                onOpenRequirement={onOpenRequirement}
                openPageDialog={openPageDialog}
                onRejectCandidate={setRejectCandidate}
              />
            ),
          },
        ]),
  ]

  const isEmptyProject = totals.features === 0 && totals.pages === 0

  return (
    <VStack gap={3}>
      {review && review.pendingCount > 0 && (
        <HStack
          hAlign="between"
          vAlign="center"
          gap={2}
          wrap="wrap"
          xstyle={treeStyles.draftStrip}
        >
          <HStack gap={2} vAlign="center">
            <StatusDot variant="warning" label="待确认草稿" />
            <Text type="supporting" weight="semibold" hasTabularNumbers>
              共 {review.pendingCount} 项 AI 建议草稿待确认
            </Text>
          </HStack>
          <Button
            label={review.approvingAll ? '同步中…' : '一键全部加入清单'}
            size="sm"
            variant="secondary"
            isLoading={review.approvingAll}
            isDisabled={locked || review.approvingAll}
            onClick={review.onApproveAll}
          />
        </HStack>
      )}

      {corrections?.correctionError && (
        <Banner
          status="error"
          title="纠偏保存失败"
          description={corrections.correctionError}
        />
      )}

      {!isEmptyProject && (
        <ScopeTreeFilterBar
          filters={filters}
          setFilters={setFilters}
          visible={visible}
          active={active}
          demoMode={demoMode}
          hideOrigin={hideOrigin}
          viewMode={viewMode}
          onViewModeChange={setViewMode}
          onExpandAll={treeState.expandAll}
          onCollapseAll={treeState.collapseAll}
          planning={planning}
          onAddPage={() => setAddPageOpen(true)}
        />
      )}

      {isEmptyProject ? (
        <EmptyState
          title={
            demoMode
              ? '该项目暂无已确认功能'
              : (emptyState?.title ?? '清单暂无需求')
          }
          description={
            demoMode
              ? '功能清单经内部确认后在此展示。'
              : (emptyState?.description ??
                '粘贴客户原话让 AI 拆解，或直接加一条库外共创需求。')
          }
          actions={
            demoMode
              ? undefined
              : (emptyState?.actions ?? (
                  <HStack gap={2} wrap="wrap" vAlign="center">
                    <Text type="supporting">
                      在左侧 AI 对话里粘贴客户原话生成候选
                    </Text>
                    {onAddGreenfield && (
                      <Button
                        label="+ 库外共创项"
                        variant="primary"
                        isDisabled={locked}
                        onClick={onAddGreenfield}
                      />
                    )}
                  </HStack>
                ))
          }
        />
      ) : visibleNodes.length === 0 ? (
        <EmptyState
          title="没有匹配筛选条件的功能"
          description="调整筛选或清空关键词。"
          actions={
            <Button
              label="清空筛选"
              variant="secondary"
              onClick={() =>
                setFilters({
                  keyword: '',
                  status: 'all',
                  origin: 'all',
                  channel: 'all',
                  layer: 'all',
                })
              }
            />
          }
        />
      ) : viewMode === 'excel' ? (
        <ScopeExcelTable
          nodes={visibleNodes}
          locked={locked}
          demoMode={demoMode}
          hideOrigin={hideOrigin}
          onOpenRequirement={onOpenRequirement}
          onTogglePrototypeInclusion={planning?.onTogglePrototypeInclusion}
          onRenameCustomPage={planning?.onRenameCustomPage}
          onDeleteCustomPage={planning?.onDeleteCustomPage}
          onAddRequirementForPage={planning?.onAddRequirementForPage}
          corrections={
            corrections
              ? {
                  onChangePageChannel: corrections.onChangePageChannel,
                  onUpdateRequirement: corrections.onUpdateRequirement,
                  onBatchUpdateRequirements:
                    corrections.onBatchUpdateRequirements,
                }
              : undefined
          }
          review={
            review
              ? {
                  reviewingId: review.reviewingId,
                  onDirectApprove: review.onDirectApprove,
                  onApprove: (cand) => review.onReview(cand, 'approve'),
                  onSupplement: review.onSupplement,
                  onReject: (cand) => setRejectCandidate(cand),
                }
              : undefined
          }
          requirementActions={requirementActions}
        />
      ) : (
        <Card padding={0}>
          <Table
            aria-label="页面与功能统一清单"
            data={treeState.visibleData}
            columns={columns}
            idKey="id"
            density="compact"
            textOverflow="wrap"
            hasHover
            plugins={{ tree }}
          />
        </Card>
      )}

      {planning && addPageOpen && (
        <NewPageDialog
          defaultChannel={
            filters.channel && filters.channel !== 'all'
              ? filters.channel
              : 'admin'
          }
          onOpenChange={setAddPageOpen}
          onCreate={planning.onCreatePage}
        />
      )}

      {rejectCandidate && review && (
        <RejectCandidateDialog
          candidateName={candidateTitleOf(rejectCandidate)}
          isPending={review.reviewingId === rejectCandidate.id}
          onCancel={() => setRejectCandidate(null)}
          onConfirm={({ note, excludeFromScope }) => {
            review.onReview(rejectCandidate, 'reject', excludeFromScope, note)
            setRejectCandidate(null)
          }}
        />
      )}

      {pageDialogRow && corrections && (
        <ScopeTreePageDialog
          row={pageDialogRow}
          pageDraftName={pageDraftName}
          onPageDraftNameChange={setPageDraftName}
          corrections={corrections}
          onClose={() => setPageDialogRow(null)}
        />
      )}
    </VStack>
  )
}
