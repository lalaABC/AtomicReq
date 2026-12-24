import { Button, HStack, Text, TextInput, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Collapsible } from '@astryxdesign/core/Collapsible'
import { Divider } from '@astryxdesign/core/Divider'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import { Spinner } from '@astryxdesign/core/Spinner'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useRef, useState } from 'react'
import type { ProjectDetail } from '../../../api/client'
import {
  type ClosureIssue,
  type ClosureReviewResult,
  closureReviewErrorMessage,
} from '../../../api/closureReview'
import type { BatchEstimateResult } from '../../../api/scopeReadiness'
import { ClosureEstimateStrip } from './ClosureEstimateStrip'
import { ClosureSummaryCard } from './ClosureSummaryCard'
import {
  closureIssueKey,
  closureVerdictLabel,
  formatReviewTime,
  shortScopeHash,
  sortClosureIssues,
} from './closureSignals'
import { collectMinimalScopeBatch, waiveClosureIssue } from './issueFixRunner'
import { MinimalScopeBatchPanel } from './MinimalScopeBatchPanel'
import { ReviewIssueList } from './ReviewIssueList'
import { ReviewQuestionAnswers } from './ReviewQuestionAnswers'
import { closureStyles } from './styles'

type Props = {
  project: ProjectDetail
  hasQuestions: boolean
  isOpen: boolean
  onOpenChange: (open: boolean) => void
  data: ClosureReviewResult | undefined
  isLoading: boolean
  loadError: unknown
  reviewError: unknown
  isReviewing: boolean
  isSaving: boolean
  isEmpty: boolean
  pendingEstimateCount: number
  isEstimating: boolean
  estimationError: unknown
  lastEstimation: BatchEstimateResult | null
  onRetryLoad: () => void
  onStartReview: () => void
  onEstimatePending: () => void
  extraInstruction?: string
  onExtraInstructionChange?: (val: string) => void
  onLocateRequirement: (id: string) => void
  onContinueToPrototype?: () => void
}

export function ClosureReviewDrawer({
  project,
  hasQuestions,
  isOpen,
  onOpenChange,
  data,
  isLoading,
  loadError,
  reviewError,
  isReviewing,
  isSaving,
  isEmpty,
  pendingEstimateCount,
  isEstimating,
  estimationError,
  lastEstimation,
  onRetryLoad,
  onStartReview,
  onEstimatePending,
  extraInstruction = '',
  onExtraInstructionChange,
  onLocateRequirement,
  onContinueToPrototype,
}: Props) {
  const questionsRef = useRef<HTMLDivElement>(null)
  const [extraOpen, setExtraOpen] = useState(false)
  const report = data?.review
  const reportKey = report ? `${report.scope_hash}:${report.reviewed_at}` : ''
  const issues = useMemo(
    () => sortClosureIssues(report?.issues ?? []),
    [report],
  )
  const [fixedKeys, setFixedKeys] = useState<Set<string>>(() => new Set())
  const [batchOpen, setBatchOpen] = useState(false)
  const queryClient = useQueryClient()
  const [waiving, setWaiving] = useState(false)
  const [waiveError, setWaiveError] = useState<string | null>(null)

  const handleWaive = async (issue: ClosureIssue, issueKey: string) => {
    setWaiveError(null)
    setWaiving(true)
    try {
      await waiveClosureIssue({ project, issue })
      setFixedKeys((prev) => {
        const next = new Set(prev)
        next.add(issueKey)
        return next
      })
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ['project-memory', project.id],
        }),
        queryClient.invalidateQueries({
          queryKey: ['scope-closure-review', project.id],
        }),
      ])
    } catch (error) {
      setWaiveError(
        error instanceof Error ? error.message : '豁免失败，请稍后重试',
      )
    } finally {
      setWaiving(false)
    }
  }

  // 报告刷新或抽屉关闭后清空本轮修补跟踪，保证下次质检按新报告重新计数
  // biome-ignore lint/correctness/useExhaustiveDependencies: reportKey 与 isOpen 是状态复位的故意触发器
  useEffect(() => {
    setFixedKeys(new Set())
    setBatchOpen(false)
  }, [reportKey, isOpen])

  const isStale = data?.status === 'stale'
  const isClosed =
    data?.status === 'current' &&
    report?.verdict === 'closed' &&
    !loadError &&
    !reviewError &&
    !isLoading &&
    !isReviewing
  const canReview = !project.revision_locked && !isEmpty && !loadError

  const issueEntries = useMemo(
    () =>
      issues.map((issue, index) => ({
        key: closureIssueKey(issue, index),
        issue,
      })),
    [issues],
  )
  const blockingEntries = useMemo(
    () => issueEntries.filter((item) => item.issue.severity !== 'suggestion'),
    [issueEntries],
  )
  const fixedBlockingCount = useMemo(
    () => blockingEntries.filter((item) => fixedKeys.has(item.key)).length,
    [blockingEntries, fixedKeys],
  )
  const totalBlockingCount = blockingEntries.length
  const remainingBlockingCount = Math.max(
    0,
    totalBlockingCount - fixedBlockingCount,
  )
  const allBlockingFixed =
    totalBlockingCount > 0 && remainingBlockingCount === 0
  const progressPct =
    totalBlockingCount > 0
      ? Math.round((fixedBlockingCount / totalBlockingCount) * 100)
      : isClosed
        ? 100
        : 0

  const batchCandidates = useMemo(
    () => collectMinimalScopeBatch(issueEntries, fixedKeys),
    [fixedKeys, issueEntries],
  )

  const reviewLabel = reviewError
    ? '重试审查'
    : !report
      ? '发起逻辑审查'
      : isClosed
        ? '再次审查'
        : pendingEstimateCount > 0
          ? allBlockingFixed || isStale
            ? '确认无误，复审并评估工时'
            : '复审并评估工时'
          : allBlockingFixed
            ? '确认无误，重新审查'
            : '重新审查'

  const showQuestions = () => {
    questionsRef.current?.scrollIntoView({ block: 'start' })
    questionsRef.current?.focus({ preventScroll: true })
  }

  return (
    <Drawer
      label="方案逻辑审查"
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      width="min(52rem, 95vw)"
      padding={0}
    >
      <VStack
        gap={0}
        style={{ height: '100dvh', maxHeight: '100%', minHeight: 0 }}
      >
        <VStack paddingInline={4} paddingBlock={3}>
          <DrawerHeader
            title="方案逻辑审查与工时评估"
            subtitle="先自主完善逻辑再发起审查；全部问题答完补充并确认无误后，统一复审并评估共创工时。"
            onOpenChange={onOpenChange}
          />
        </VStack>
        <Divider />

        <VStack
          gap={3}
          padding={4}
          isScrollable
          style={{ flex: '1 1 auto', minHeight: 0 }}
        >
          {project.revision_locked && (
            <Banner
              status="info"
              title="项目已锁版，仅可查看"
              description="如需更新答复或补充口径，请先开启新修订版。"
            />
          )}

          {loadError ? (
            <Banner
              status="error"
              title="质检状态读取失败"
              description={closureReviewErrorMessage(loadError)}
              endContent={
                <Button
                  label="重新加载"
                  size="sm"
                  variant="secondary"
                  onClick={onRetryLoad}
                />
              }
            />
          ) : reviewError ? (
            <Banner
              status="error"
              title="本次质检失败"
              description={closureReviewErrorMessage(reviewError)}
            />
          ) : isReviewing || isLoading ? (
            <VStack gap={2} xstyle={closureStyles.summaryCard}>
              <HStack gap={2} vAlign="center" role="status">
                <Spinner
                  size="sm"
                  label={
                    isReviewing ? '正在执行闭环质检…' : '正在读取质检状态…'
                  }
                />
                <Text type="body" weight="semibold">
                  {isReviewing
                    ? 'AI 正在通读全部需求、流程与规则核查闭环…'
                    : '正在加载最近质检结果…'}
                </Text>
              </HStack>
            </VStack>
          ) : !report ? (
            <VStack gap={2} xstyle={closureStyles.summaryCard}>
              <Text type="body" weight="semibold">
                {isEmpty ? '当前暂无已纳入需求' : '请先完善清单逻辑后发起审查'}
              </Text>
              <Text type="supporting">
                {isEmpty
                  ? '请先在功能清单中纳入本期需求，再发起逻辑审查。'
                  : '先人工补充描述、页面与规则，再点击「发起逻辑审查」，AI 将集中指出遗漏与待确认问题。'}
              </Text>
            </VStack>
          ) : (
            <ClosureSummaryCard
              report={report}
              isClosed={isClosed}
              isStale={isStale}
              pendingEstimateCount={pendingEstimateCount}
              totalBlockingCount={totalBlockingCount}
              fixedBlockingCount={fixedBlockingCount}
              remainingBlockingCount={remainingBlockingCount}
              allBlockingFixed={allBlockingFixed}
              progressPct={progressPct}
              revisionLocked={project.revision_locked}
              batchOpen={batchOpen}
              batchCount={batchCandidates.length}
              isSaving={isSaving}
              isReviewing={isReviewing}
              onOpenBatch={() => setBatchOpen(true)}
            />
          )}

          {batchOpen && batchCandidates.length > 0 && (
            <MinimalScopeBatchPanel
              project={project}
              items={batchCandidates}
              onCancel={() => setBatchOpen(false)}
              onApplied={(appliedKeys) => {
                setBatchOpen(false)
                setFixedKeys((prev) => {
                  const next = new Set(prev)
                  for (const key of appliedKeys) next.add(key)
                  return next
                })
              }}
            />
          )}

          <ClosureEstimateStrip
            pendingCount={pendingEstimateCount}
            isClosed={isClosed}
            isLocked={project.revision_locked}
            isBusy={isReviewing || isEstimating || isSaving}
            lastEstimation={lastEstimation}
            estimationError={estimationError}
            onEstimatePending={onEstimatePending}
          />

          <VStack ref={questionsRef} tabIndex={-1} gap={0}>
            <ReviewQuestionAnswers
              project={project}
              isOpen={isOpen}
              busy={isReviewing || isSaving}
            />
          </VStack>

          {waiveError && (
            <Banner
              status="error"
              title="豁免失败"
              description={waiveError}
              isDismissable
              onDismiss={() => setWaiveError(null)}
            />
          )}
          {report && !loadError && issues.length > 0 && (
            <VStack gap={2} role="region" aria-label="逐项处理审核缺口">
              <ReviewIssueList
                key={reportKey}
                issues={issues}
                project={project}
                busy={isReviewing || isLoading || isSaving}
                fixedKeys={fixedKeys}
                onIssueFixed={(issueKey) => {
                  setFixedKeys((prev) => {
                    if (prev.has(issueKey)) return prev
                    const next = new Set(prev)
                    next.add(issueKey)
                    return next
                  })
                }}
                onShowQuestions={hasQuestions ? showQuestions : undefined}
                onLocateRequirement={onLocateRequirement}
                onWaive={(issue, issueKey) => void handleWaive(issue, issueKey)}
                waivePending={waiving}
              />
            </VStack>
          )}

          {report && !loadError && (
            <Collapsible
              defaultIsOpen={false}
              trigger={<Text type="supporting">质检元数据与范围指纹</Text>}
            >
              <VStack gap={1} paddingBlock={1}>
                <Text type="supporting">
                  结论：{closureVerdictLabel(report.verdict)} · 时间：
                  {formatReviewTime(report.reviewed_at)}
                </Text>
                <Text type="supporting">
                  模型：{report.model || '未提供'} · 报告范围{' '}
                  {shortScopeHash(report.scope_hash)}
                  {isStale && ` · 当前范围 ${shortScopeHash(data?.scope_hash)}`}
                </Text>
              </VStack>
            </Collapsible>
          )}
        </VStack>

        <Divider />

        {canReview && onExtraInstructionChange && extraOpen && (
          <VStack paddingInline={3} paddingBlock={2}>
            <TextInput
              label="本次审核附加要求（仅本次生效）"
              value={extraInstruction}
              onChange={onExtraInstructionChange}
              placeholder="例如：重点核查退费与异常回滚链路"
              isDisabled={isReviewing}
            />
          </VStack>
        )}

        <HStack
          padding={3}
          hAlign="between"
          vAlign="center"
          gap={2}
          wrap="wrap"
        >
          <Text type="supporting" role="status">
            {isSaving
              ? '正在保存口径…'
              : isEstimating
                ? '正在统一评估共创功能工时…'
                : isClosed && pendingEstimateCount === 0
                  ? '逻辑已闭环且工时已完备，可继续生成原型。'
                  : isClosed
                    ? `尚有 ${pendingEstimateCount} 项共创功能待评估工时。`
                    : allBlockingFixed
                      ? '缺口已全部补齐，确认无误后点击右侧复审并评估工时。'
                      : totalBlockingCount > 0
                        ? `还剩 ${remainingBlockingCount} 项缺口，补完确认后再复审并评估工时。`
                        : '请先完善方案逻辑后发起审查。'}
          </Text>
          <HStack gap={2} vAlign="center" wrap="wrap">
            {canReview && onExtraInstructionChange && (
              <Button
                label={extraOpen ? '收起附加要求' : '附加要求'}
                variant="ghost"
                size="sm"
                onClick={() => setExtraOpen((on) => !on)}
              />
            )}
            <Button
              label="关闭"
              variant="ghost"
              size="sm"
              onClick={() => onOpenChange(false)}
            />
            {canReview && (
              <Button
                label={isReviewing ? '审查并评估中…' : reviewLabel}
                size="sm"
                variant={
                  isClosed
                    ? 'secondary'
                    : allBlockingFixed || isStale || !report
                      ? 'primary'
                      : 'secondary'
                }
                isLoading={isReviewing}
                isDisabled={
                  isLoading || isReviewing || isEstimating || isSaving
                }
                onClick={onStartReview}
              />
            )}
            {isClosed &&
              pendingEstimateCount === 0 &&
              onContinueToPrototype &&
              !isEmpty && (
                <Button
                  label="继续生成页面原型"
                  size="sm"
                  variant="primary"
                  onClick={onContinueToPrototype}
                />
              )}
          </HStack>
        </HStack>
      </VStack>
    </Drawer>
  )
}
