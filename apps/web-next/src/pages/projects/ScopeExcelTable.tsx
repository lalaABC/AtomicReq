import {
  Button,
  Card,
  HStack,
  Icon,
  StatusDot,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { IconButton } from '@astryxdesign/core/IconButton'
import {
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
} from '@astryxdesign/core/Table'
import { colorVars } from '@astryxdesign/core/theme/tokens.stylex'
import {
  CheckIcon,
  PencilSquareIcon,
  PlusIcon,
  RectangleGroupIcon,
  TrashIcon,
  XMarkIcon,
} from '@heroicons/react/24/outline'
import * as stylex from '@stylexjs/stylex'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { UpdateProjectRequirementInput } from '../../api/batch1'
import type { AssemblyCandidate, ProjectRequirement } from '../../api/client'
import type { PageChannel } from './pageListModel'
import { formatHours, isEstimatePending } from './projectMeta'
import {
  buildExcelScopeRows,
  type ExcelScopeRow,
  replaceModuleL1Path,
  replaceModuleL2Block,
  scaleEstimateToHours,
} from './scopeExcelModel'
import type { ScopeNode } from './scopeTreeModel'

export type ExcelTableCorrections = {
  onChangePageChannel: (identityKey: string, channel: PageChannel) => void
  onUpdateRequirement?: (
    requirementId: string,
    patch: UpdateProjectRequirementInput,
  ) => Promise<void>
  onBatchUpdateRequirements?: (
    updates: Array<{
      requirementId: string
      patch: UpdateProjectRequirementInput
    }>,
  ) => Promise<void>
}

export type ExcelTableReview = {
  reviewingId: string | null
  onDirectApprove?: (candidate: AssemblyCandidate) => void
  onApprove: (candidate: AssemblyCandidate) => void
  onSupplement: (candidate: AssemblyCandidate) => void
  onReject: (candidate: AssemblyCandidate) => void
}

export type ExcelTableRequirementActions = {
  deletingId: string | null
  onEdit: (req: ProjectRequirement) => void
  onDelete: (req: ProjectRequirement) => void
}

const PRIORITY_CYCLE: Record<string, string> = {
  P0: 'P1',
  P1: 'P2',
  P2: 'P0',
}

const excelStyles = stylex.create({
  scrollWrap: {
    width: '100%',
    overflowX: 'auto',
  },
  table: {
    width: '100%',
    minWidth: '680px',
    borderCollapse: 'collapse',
    tableLayout: 'fixed',
  },
  headerCell: {
    backgroundColor: colorVars['--color-background-muted'],
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    paddingBlock: '7px',
    paddingInline: '8px',
    textAlign: 'start',
    verticalAlign: 'middle',
  },
  headerCellEnd: {
    textAlign: 'end',
  },
  headerCellCenter: {
    textAlign: 'center',
  },
  bodyCell: {
    borderWidth: '1px',
    borderStyle: 'solid',
    borderColor: colorVars['--color-border'],
    paddingBlock: '6px',
    paddingInline: '8px',
    verticalAlign: 'top',
    transition: 'box-shadow 100ms ease, background-color 100ms ease',
    ':focus-within': {
      boxShadow: `inset 0 0 0 2px ${colorVars['--color-info']}`,
      backgroundColor: colorVars['--color-background-surface'],
    },
  },
  editableCell: {
    cursor: 'text',
  },
  mergedCell: {
    backgroundColor: colorVars['--color-background-card'],
    verticalAlign: 'top',
  },
  priorityCell: {
    textAlign: 'center',
    verticalAlign: 'top',
  },
  hoursCell: {
    textAlign: 'end',
    verticalAlign: 'top',
  },
  actionCell: {
    textAlign: 'end',
    verticalAlign: 'top',
  },
  colChannel: { width: '76px' },
  colL1: { width: '152px' },
  colL2: { width: '124px' },
  colL3: { width: '152px' },
  colDesc: { width: 'auto' },
  colPriority: { width: '62px' },
  colHours: { width: '58px' },
  colActions: { width: '68px' },
  sheetInput: {
    width: '100%',
    borderWidth: 0,
    outline: 'none',
    backgroundColor: 'transparent',
    padding: 0,
    margin: 0,
    fontFamily: 'inherit',
    fontSize: 'var(--text-body-size)',
    lineHeight: 'var(--text-body-leading)',
    color: colorVars['--color-text-primary'],
    fontWeight: 'inherit',
  },
  sheetInputSemibold: {
    fontWeight: 600,
  },
  sheetInputEnd: {
    textAlign: 'end',
    fontVariantNumeric: 'tabular-nums',
  },
  sheetTextarea: {
    width: '100%',
    borderWidth: 0,
    outline: 'none',
    backgroundColor: 'transparent',
    padding: 0,
    margin: 0,
    resize: 'none',
    overflow: 'hidden',
    maxHeight: '62px',
    fontFamily: 'inherit',
    fontSize: 'var(--text-supporting-size)',
    lineHeight: 'var(--text-supporting-leading)',
    color: colorVars['--color-text-primary'],
    display: 'block',
    ':focus': {
      maxHeight: 'none',
    },
  },
  protoIconBtn: {
    flexShrink: 0,
  },
})

function focusCellInput(cellEl: HTMLElement, eventTarget: EventTarget | null) {
  if (
    eventTarget instanceof HTMLElement &&
    eventTarget.closest('button, input, textarea, [data-sheet-cell]')
  ) {
    return
  }
  const input = cellEl.querySelector<HTMLElement>('[data-sheet-cell]')
  input?.focus()
}

function focusAdjacentCell(
  current: HTMLElement,
  colKey: string,
  rowIndex: number,
  delta: number,
) {
  const table = current.closest('table')
  if (!table) return
  const next = table.querySelector<HTMLElement>(
    `[data-sheet-cell="${rowIndex + delta}:${colKey}"]`,
  )
  next?.focus()
}

function SheetInput({
  value,
  ariaLabel,
  cellKey,
  rowIndex,
  editable,
  semibold = false,
  alignEnd = false,
  placeholder,
  onCommit,
}: {
  value: string
  ariaLabel: string
  cellKey: string
  rowIndex: number
  editable: boolean
  semibold?: boolean
  alignEnd?: boolean
  placeholder?: string
  onCommit: (nextValue: string) => Promise<void> | void
}) {
  const [draft, setDraft] = useState(value)
  const focusedRef = useRef(false)

  useEffect(() => {
    if (!focusedRef.current) setDraft(value)
  }, [value])

  if (!editable) {
    return (
      <Text type="body" weight={semibold ? 'semibold' : undefined}>
        {value || '—'}
      </Text>
    )
  }

  const submitIfChanged = () => {
    if (draft.trim() !== value.trim()) {
      void onCommit(draft)
    }
  }

  return (
    <input
      type="text"
      aria-label={ariaLabel}
      data-sheet-cell={`${rowIndex}:${cellKey}`}
      value={draft}
      placeholder={placeholder}
      onFocus={(e) => {
        focusedRef.current = true
        e.currentTarget.select()
      }}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={() => {
        focusedRef.current = false
        submitIfChanged()
      }}
      onKeyDown={(e) => {
        if (e.key === 'Enter') {
          e.preventDefault()
          submitIfChanged()
          focusAdjacentCell(e.currentTarget, cellKey, rowIndex, 1)
        } else if (e.key === 'ArrowDown') {
          e.preventDefault()
          submitIfChanged()
          focusAdjacentCell(e.currentTarget, cellKey, rowIndex, 1)
        } else if (e.key === 'ArrowUp') {
          e.preventDefault()
          submitIfChanged()
          focusAdjacentCell(e.currentTarget, cellKey, rowIndex, -1)
        } else if (e.key === 'Escape') {
          e.preventDefault()
          setDraft(value)
          e.currentTarget.blur()
        }
      }}
      {...stylex.props(
        excelStyles.sheetInput,
        semibold && excelStyles.sheetInputSemibold,
        alignEnd && excelStyles.sheetInputEnd,
      )}
    />
  )
}

function syncTextareaHeight(el: HTMLTextAreaElement | null) {
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${el.scrollHeight}px`
}

function SheetTextarea({
  value,
  ariaLabel,
  cellKey,
  rowIndex,
  editable,
  placeholder,
  onCommit,
}: {
  value: string
  ariaLabel: string
  cellKey: string
  rowIndex: number
  editable: boolean
  placeholder?: string
  onCommit: (nextValue: string) => Promise<void> | void
}) {
  const [draft, setDraft] = useState(value)
  const focusedRef = useRef(false)
  const ref = useRef<HTMLTextAreaElement | null>(null)

  useEffect(() => {
    if (!focusedRef.current) setDraft(value)
    syncTextareaHeight(ref.current)
  }, [value])

  if (!editable) {
    return (
      <Text type="supporting" color={value ? 'primary' : 'secondary'}>
        {value || '—'}
      </Text>
    )
  }

  const submitIfChanged = () => {
    if (draft.trim() !== value.trim()) {
      void onCommit(draft)
    }
  }

  return (
    <textarea
      ref={ref}
      rows={1}
      aria-label={ariaLabel}
      data-sheet-cell={`${rowIndex}:${cellKey}`}
      value={draft}
      placeholder={placeholder}
      onFocus={(e) => {
        focusedRef.current = true
        syncTextareaHeight(e.currentTarget)
      }}
      onChange={(e) => {
        setDraft(e.target.value)
        syncTextareaHeight(e.currentTarget)
      }}
      onBlur={() => {
        focusedRef.current = false
        submitIfChanged()
      }}
      onKeyDown={(e) => {
        if (e.key === 'Enter' && !e.shiftKey) {
          e.preventDefault()
          submitIfChanged()
          focusAdjacentCell(e.currentTarget, cellKey, rowIndex, 1)
        } else if (e.key === 'Escape') {
          e.preventDefault()
          setDraft(value)
          e.currentTarget.blur()
        }
      }}
      {...stylex.props(excelStyles.sheetTextarea)}
    />
  )
}

export function ScopeExcelTable({
  nodes,
  locked,
  demoMode = false,
  hideOrigin = false,
  onOpenRequirement: _onOpenRequirement,
  onTogglePrototypeInclusion,
  onRenameCustomPage,
  onDeleteCustomPage,
  onAddRequirementForPage,
  corrections,
  review,
  requirementActions,
}: {
  nodes: ScopeNode[]
  locked: boolean
  demoMode?: boolean
  hideOrigin?: boolean
  onOpenRequirement: (id: string) => void
  onTogglePrototypeInclusion?: (pageId: string) => void
  onRenameCustomPage?: (pageId: string, nextName: string) => void
  onDeleteCustomPage?: (pageId: string) => void
  onAddRequirementForPage?: (page: {
    module: string
    name: string
    channel: PageChannel
  }) => void
  corrections?: ExcelTableCorrections
  review?: ExcelTableReview
  requirementActions?: ExcelTableRequirementActions
}) {
  const rows = useMemo(() => buildExcelScopeRows(nodes), [nodes])
  const [saveError, setSaveError] = useState<string | null>(null)

  const canInlineEdit =
    !locked &&
    !demoMode &&
    Boolean(
      corrections?.onUpdateRequirement ||
        corrections?.onBatchUpdateRequirements,
    )

  const runSave = async (action: () => Promise<void>) => {
    setSaveError(null)
    try {
      await action()
    } catch (err) {
      setSaveError(err instanceof Error ? err.message : '保存失败，请重试')
    }
  }

  const runBatchSave = async (
    updates: Array<{
      requirementId: string
      patch: UpdateProjectRequirementInput
    }>,
  ) => {
    if (updates.length === 0) return
    await runSave(async () => {
      if (corrections?.onBatchUpdateRequirements) {
        await corrections.onBatchUpdateRequirements(updates)
        return
      }
      await Promise.all(
        updates.map((item) =>
          corrections?.onUpdateRequirement?.(item.requirementId, item.patch),
        ),
      )
    })
  }

  return (
    <VStack gap={2}>
      {saveError && (
        <Banner status="error" title="单元格保存失败" description={saveError} />
      )}
      <Card padding={0}>
        <VStack gap={0} xstyle={excelStyles.scrollWrap}>
          <table aria-label="功能明细表" {...stylex.props(excelStyles.table)}>
            <TableHeader>
              <TableRow isHeaderRow>
                <TableHeaderCell
                  xstyle={[excelStyles.headerCell, excelStyles.colChannel]}
                >
                  <Text type="label" weight="semibold">
                    端
                  </Text>
                </TableHeaderCell>
                <TableHeaderCell
                  xstyle={[excelStyles.headerCell, excelStyles.colL1]}
                >
                  <Text type="label" weight="semibold">
                    页面（一级）
                  </Text>
                </TableHeaderCell>
                <TableHeaderCell
                  xstyle={[excelStyles.headerCell, excelStyles.colL2]}
                >
                  <Text type="label" weight="semibold">
                    功能块（二级）
                  </Text>
                </TableHeaderCell>
                <TableHeaderCell
                  xstyle={[excelStyles.headerCell, excelStyles.colL3]}
                >
                  <Text type="label" weight="semibold">
                    功能点（三级）
                  </Text>
                </TableHeaderCell>
                <TableHeaderCell
                  xstyle={[excelStyles.headerCell, excelStyles.colDesc]}
                >
                  <Text type="label" weight="semibold">
                    描述
                  </Text>
                </TableHeaderCell>
                <TableHeaderCell
                  xstyle={[
                    excelStyles.headerCell,
                    excelStyles.headerCellCenter,
                    excelStyles.colPriority,
                  ]}
                >
                  <Text type="label" weight="semibold">
                    优先级
                  </Text>
                </TableHeaderCell>
                <TableHeaderCell
                  xstyle={[
                    excelStyles.headerCell,
                    excelStyles.headerCellEnd,
                    excelStyles.colHours,
                  ]}
                >
                  <Text type="label" weight="semibold">
                    工时
                  </Text>
                </TableHeaderCell>
                {!hideOrigin && (
                  <TableHeaderCell
                    xstyle={[
                      excelStyles.headerCell,
                      excelStyles.headerCellEnd,
                      excelStyles.colActions,
                    ]}
                  >
                    <Text type="label" weight="semibold">
                      操作
                    </Text>
                  </TableHeaderCell>
                )}
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((row, rowIndex) => {
                const feature = row.feature
                const req = feature?.requirement
                const cand = feature?.candidate
                const isConfirmed = Boolean(req)

                const confirmedInL1 =
                  row.l1Span > 0
                    ? rows.slice(rowIndex, rowIndex + row.l1Span).filter(
                        (
                          r,
                        ): r is ExcelScopeRow & {
                          feature: { requirement: ProjectRequirement }
                        } => Boolean(r.feature?.requirement),
                      )
                    : []
                const confirmedInL2 =
                  row.l2Span > 0
                    ? rows.slice(rowIndex, rowIndex + row.l2Span).filter(
                        (
                          r,
                        ): r is ExcelScopeRow & {
                          feature: { requirement: ProjectRequirement }
                        } => Boolean(r.feature?.requirement),
                      )
                    : []

                const canEditEmptyCustomPage =
                  !locked &&
                  !demoMode &&
                  Boolean(
                    row.isEmptyPage &&
                      row.pageInfo?.isCustom &&
                      onRenameCustomPage,
                  )
                const l1Editable =
                  (canInlineEdit && confirmedInL1.length > 0) ||
                  canEditEmptyCustomPage
                const l2Editable = canInlineEdit && confirmedInL2.length > 0
                const rowEditable = canInlineEdit && Boolean(req)

                return (
                  <TableRow key={row.key}>
                    {row.channelSpan > 0 && (
                      <TableCell
                        rowSpan={row.channelSpan}
                        xstyle={[excelStyles.bodyCell, excelStyles.mergedCell]}
                      >
                        <Text type="body" weight="semibold">
                          {row.channelLabel}
                        </Text>
                      </TableCell>
                    )}

                    {row.l1Span > 0 && (
                      <TableCell
                        rowSpan={row.l1Span}
                        onClick={
                          l1Editable
                            ? (e) => focusCellInput(e.currentTarget, e.target)
                            : undefined
                        }
                        xstyle={[
                          excelStyles.bodyCell,
                          excelStyles.mergedCell,
                          l1Editable && excelStyles.editableCell,
                        ]}
                      >
                        <HStack gap={1} vAlign="center" wrap="nowrap">
                          {!row.isBackend && row.pageInfo && (
                            <IconButton
                              label={
                                row.pageInfo.includeInPrototype
                                  ? '已纳入原型，点击取消'
                                  : '未纳入原型，点击纳入'
                              }
                              size="sm"
                              variant="ghost"
                              isDisabled={locked || !onTogglePrototypeInclusion}
                              tooltip={
                                row.pageInfo.includeInPrototype
                                  ? '画原型（点击取消）'
                                  : '不画原型（点击纳入）'
                              }
                              xstyle={excelStyles.protoIconBtn}
                              icon={
                                <Icon
                                  icon={RectangleGroupIcon}
                                  size="sm"
                                  color={
                                    row.pageInfo.includeInPrototype
                                      ? 'info'
                                      : 'disabled'
                                  }
                                />
                              }
                              onClick={() =>
                                row.pageInfo &&
                                onTogglePrototypeInclusion?.(row.pageInfo.id)
                              }
                            />
                          )}
                          <SheetInput
                            value={row.l1}
                            ariaLabel="一级页面或模块"
                            cellKey="l1"
                            rowIndex={rowIndex}
                            semibold
                            editable={l1Editable}
                            onCommit={async (next) => {
                              const nextL1 = next.trim()
                              if (!nextL1 || nextL1 === row.l1) return
                              if (row.pageInfo?.isCustom) {
                                onRenameCustomPage?.(row.pageInfo.id, nextL1)
                              }
                              await runBatchSave(
                                confirmedInL1.map((r) => ({
                                  requirementId: r.feature.requirement.id,
                                  patch: r.isBackend
                                    ? {
                                        custom_module_path: replaceModuleL1Path(
                                          r.feature.requirement
                                            .custom_module_path ||
                                            r.feature.requirement.module_path,
                                          nextL1,
                                        ),
                                      }
                                    : { page_name: nextL1 },
                                })),
                              )
                            }}
                          />
                        </HStack>
                      </TableCell>
                    )}

                    {row.l2Span > 0 && (
                      <TableCell
                        rowSpan={row.l2Span}
                        onClick={
                          l2Editable
                            ? (e) => focusCellInput(e.currentTarget, e.target)
                            : undefined
                        }
                        xstyle={[
                          excelStyles.bodyCell,
                          excelStyles.mergedCell,
                          l2Editable && excelStyles.editableCell,
                        ]}
                      >
                        <SheetInput
                          value={row.l2 === '—' ? '' : row.l2}
                          placeholder="—"
                          ariaLabel="二级功能块"
                          cellKey="l2"
                          rowIndex={rowIndex}
                          editable={l2Editable}
                          onCommit={async (next) => {
                            const nextL2 = next.trim() || '—'
                            if (nextL2 === row.l2) return
                            await runBatchSave(
                              confirmedInL2.map((r) => ({
                                requirementId: r.feature.requirement.id,
                                patch: {
                                  custom_module_path: replaceModuleL2Block(
                                    r.feature.requirement.custom_module_path ||
                                      r.feature.requirement.module_path,
                                    r.moduleName,
                                    nextL2,
                                  ),
                                },
                              })),
                            )
                          }}
                        />
                      </TableCell>
                    )}

                    <TableCell
                      onClick={
                        rowEditable
                          ? (e) => focusCellInput(e.currentTarget, e.target)
                          : undefined
                      }
                      xstyle={[
                        excelStyles.bodyCell,
                        rowEditable && excelStyles.editableCell,
                      ]}
                    >
                      {row.isEmptyPage ? (
                        <Text type="supporting" color="secondary">
                          暂无功能点
                        </Text>
                      ) : (
                        <HStack gap={1} vAlign="center" wrap="nowrap">
                          {!isConfirmed && !demoMode && (
                            <StatusDot variant="warning" label="待确认" />
                          )}
                          <SheetInput
                            value={feature?.name ?? ''}
                            ariaLabel="三级功能点"
                            cellKey="name"
                            rowIndex={rowIndex}
                            semibold
                            editable={rowEditable}
                            onCommit={async (next) => {
                              const nextName = next.trim()
                              if (!nextName || !req) return
                              await runSave(
                                () =>
                                  corrections?.onUpdateRequirement?.(req.id, {
                                    name: nextName,
                                  }) ?? Promise.resolve(),
                              )
                            }}
                          />
                        </HStack>
                      )}
                    </TableCell>

                    <TableCell
                      onClick={
                        rowEditable
                          ? (e) => focusCellInput(e.currentTarget, e.target)
                          : undefined
                      }
                      xstyle={[
                        excelStyles.bodyCell,
                        rowEditable && excelStyles.editableCell,
                      ]}
                    >
                      {row.isEmptyPage ? (
                        <Text type="supporting" color="secondary">
                          {row.description || '—'}
                        </Text>
                      ) : (
                        <SheetTextarea
                          value={row.description}
                          placeholder={rowEditable ? '点击填写描述…' : '—'}
                          ariaLabel="功能描述"
                          cellKey="desc"
                          rowIndex={rowIndex}
                          editable={rowEditable}
                          onCommit={async (next) => {
                            if (!req) return
                            await runSave(
                              () =>
                                corrections?.onUpdateRequirement?.(req.id, {
                                  description: next.trim(),
                                }) ?? Promise.resolve(),
                            )
                          }}
                        />
                      )}
                    </TableCell>

                    <TableCell
                      xstyle={[excelStyles.bodyCell, excelStyles.priorityCell]}
                    >
                      {req ? (
                        rowEditable ? (
                          <Button
                            label={req.priority || 'P1'}
                            size="sm"
                            variant="ghost"
                            tooltip="点击切换优先级（P0 → P1 → P2）"
                            onClick={() => {
                              const current = PRIORITY_CYCLE[req.priority]
                                ? req.priority
                                : 'P1'
                              const next = PRIORITY_CYCLE[current]
                              void runSave(
                                () =>
                                  corrections?.onUpdateRequirement?.(req.id, {
                                    priority: next,
                                  }) ?? Promise.resolve(),
                              )
                            }}
                          />
                        ) : (
                          <Text type="supporting">{req.priority || 'P1'}</Text>
                        )
                      ) : (
                        <Text type="supporting">—</Text>
                      )}
                    </TableCell>

                    <TableCell
                      onClick={
                        rowEditable && !isEstimatePending(req)
                          ? (e) => focusCellInput(e.currentTarget, e.target)
                          : undefined
                      }
                      xstyle={[
                        excelStyles.bodyCell,
                        excelStyles.hoursCell,
                        rowEditable &&
                          !isEstimatePending(req) &&
                          excelStyles.editableCell,
                      ]}
                    >
                      {row.isEmptyPage || !feature ? (
                        <Text type="supporting">—</Text>
                      ) : isEstimatePending(req) ? (
                        <Text type="supporting">
                          {demoMode ? '—' : '待审查评估'}
                        </Text>
                      ) : rowEditable && req ? (
                        <SheetInput
                          value={String(feature.hours)}
                          ariaLabel="工时（小时）"
                          cellKey="hours"
                          rowIndex={rowIndex}
                          alignEnd
                          editable
                          onCommit={async (next) => {
                            const parsed = Number(
                              next.replace(/h$/i, '').trim(),
                            )
                            if (!Number.isFinite(parsed) || parsed < 0) return
                            const nextEstimate = scaleEstimateToHours(
                              req.estimate,
                              parsed,
                              feature.layer,
                            )
                            await runSave(
                              () =>
                                corrections?.onUpdateRequirement?.(req.id, {
                                  estimate: nextEstimate,
                                }) ?? Promise.resolve(),
                            )
                          }}
                        />
                      ) : (
                        <Text type="body" hasTabularNumbers>
                          {formatHours(feature.hours)}
                        </Text>
                      )}
                    </TableCell>

                    {!hideOrigin && (
                      <TableCell
                        xstyle={[excelStyles.bodyCell, excelStyles.actionCell]}
                      >
                        {row.isEmptyPage && row.pageInfo ? (
                          <HStack gap={0} hAlign="end" wrap="nowrap">
                            {onAddRequirementForPage && !locked && (
                              <IconButton
                                label="在此页新增功能"
                                size="sm"
                                variant="ghost"
                                tooltip={`在「${row.pageName}」下新增功能`}
                                icon={<PlusIcon />}
                                onClick={() =>
                                  onAddRequirementForPage({
                                    module: row.moduleName,
                                    name: row.pageName,
                                    channel:
                                      row.channel === 'backend'
                                        ? 'admin'
                                        : row.channel,
                                  })
                                }
                              />
                            )}
                            {row.pageInfo.isCustom &&
                              onDeleteCustomPage &&
                              !locked && (
                                <IconButton
                                  label="删除空页面"
                                  size="sm"
                                  variant="ghost"
                                  tooltip="删除这个自定义空页"
                                  icon={<TrashIcon />}
                                  onClick={() =>
                                    row.pageInfo &&
                                    onDeleteCustomPage(row.pageInfo.id)
                                  }
                                />
                              )}
                          </HStack>
                        ) : req ? (
                          requirementActions ? (
                            <IconButton
                              label="移除"
                              size="sm"
                              variant="ghost"
                              tooltip="从清单移除"
                              isDisabled={
                                locked ||
                                requirementActions.deletingId === req.id
                              }
                              icon={<TrashIcon />}
                              onClick={() => requirementActions.onDelete(req)}
                            />
                          ) : null
                        ) : cand && review ? (
                          <HStack gap={0} hAlign="end" wrap="nowrap">
                            <IconButton
                              label="加入清单"
                              size="sm"
                              variant="ghost"
                              tooltip="加入清单"
                              isDisabled={
                                locked || review.reviewingId === cand.id
                              }
                              icon={<CheckIcon />}
                              onClick={() =>
                                review.onDirectApprove
                                  ? review.onDirectApprove(cand)
                                  : review.onApprove(cand)
                              }
                            />
                            <IconButton
                              label="修改"
                              size="sm"
                              variant="ghost"
                              tooltip="修改后再加入"
                              isDisabled={locked}
                              icon={<PencilSquareIcon />}
                              onClick={() => review.onSupplement(cand)}
                            />
                            <IconButton
                              label="移除"
                              size="sm"
                              variant="ghost"
                              tooltip="暂不纳入"
                              isDisabled={
                                locked || review.reviewingId === cand.id
                              }
                              icon={<XMarkIcon />}
                              onClick={() => review.onReject(cand)}
                            />
                          </HStack>
                        ) : null}
                      </TableCell>
                    )}
                  </TableRow>
                )
              })}
            </TableBody>
          </table>
        </VStack>
      </Card>
    </VStack>
  )
}
