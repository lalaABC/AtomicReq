import { VStack } from '@astryxdesign/core'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useRef, useState } from 'react'
import type { ProjectReviewDecisionResponse } from '../../../api/batch1'
import {
  ApiError,
  downloadReviewWord,
  type ProjectDetail,
  request,
  type UserInfo,
} from '../../../api/client'
import { useConfirmationState } from '../../../api/confirmation'
import { projectKey, reviewsKey } from '../../../api/queryKeys'
import {
  canApproveProjectReview,
  canReviewPromotions,
  canSubmitProjectReview,
} from '../../../auth/permissions'
import type { WorkspaceTab } from '../../../shell/router'
import { ConfirmationPanel } from '../ConfirmationPanel'
import { type DraftAdjustment, packReviewSummary } from '../reviewAdjustments'
import { useScopeReadiness } from '../scope-review/useScopeReadiness'
import { AdjustHoursDialog } from './AdjustHoursDialog'
import { GateCheckCard } from './GateCheckCard'
import { buildHistoryColumns } from './historyColumns'
import { LockProgressCard } from './LockProgressCard'
import { buildLockProgressState } from './lockProgress'
import { ReviewDecisionCard } from './ReviewDecisionCard'
import { ReviewHistoryCard } from './ReviewHistoryCard'
import { ReviewOverviewCard } from './ReviewOverviewCard'
import { buildReviewColumns } from './reviewColumns'
import type { Action, Review } from './types'
import { useAdjustDialog } from './useAdjustDialog'

export function LockHoursPanel({
  project,
  user,
  draftAdjustments,
  setDraftAdjustments,
  comment,
  setComment,
  onPromoted,
  onNavigateTab,
}: {
  project: ProjectDetail
  user: UserInfo
  /** 顶栏与面板共用同一份调时草稿，避免顶栏批准丢调时。 */
  draftAdjustments: Record<string, DraftAdjustment>
  setDraftAdjustments: (
    value:
      | Record<string, DraftAdjustment>
      | ((
          prev: Record<string, DraftAdjustment>,
        ) => Record<string, DraftAdjustment>),
  ) => void
  /** 顶栏与面板共用同一份评审意见。 */
  comment: string
  setComment: (value: string) => void
  onPromoted: (count: number) => void
  onNavigateTab?: (tab: WorkspaceTab) => void
}) {
  const cache = useQueryClient()
  const path = `/projects/${encodeURIComponent(project.id)}/reviews`
  const history = useQuery({
    queryKey: reviewsKey(project.id),
    queryFn: () => request<Review[]>(path),
  })
  const confirmation = useConfirmationState(project.id)
  const readiness = useScopeReadiness(project.id)
  const locateFirst = useRef<() => void>(null)

  const {
    editingReq,
    dialogInputs,
    setDialogInputs,
    dialogReason,
    setDialogReason,
    openAdjustDialog,
    closeAdjustDialog,
    dialogEvaluation,
    handleSaveDialog,
    handleResetDialogRow,
  } = useAdjustDialog({
    draftAdjustments,
    setDraftAdjustments,
  })
  const [approveBanner, setApproveBanner] = useState<{
    promotedCount: number
  } | null>(null)

  const current = history.data?.[0]
  const pending = Boolean(
    current && ['submitted', 'pending_approval'].includes(current.status),
  )
  const isApproved =
    project.stage === 'approved' ||
    (project.revision_locked && current?.status === 'approved')
  const isRejected = !project.revision_locked && current?.status === 'rejected'
  const allowApprove = canApproveProjectReview(user)
  const allowSubmit = canSubmitProjectReview(user)
  const allowPromotions = canReviewPromotions(user)
  const canDecide = pending && allowApprove
  const canSubmit =
    allowSubmit &&
    !pending &&
    !project.revision_locked &&
    project.stage !== 'approved'

  const openRequiredCount = confirmation.data?.unresolved_count ?? 0
  const evidenceRecorded =
    confirmation.data?.confirmation_evidence === 'recorded'
  const hasIncluded = project.included_count > 0
  const isUnlocked = !project.revision_locked
  const questionsCleared =
    confirmation.isSuccess && openRequiredCount === 0 && evidenceRecorded
  const scopeReady = Boolean(readiness.data?.ready)
  const allGatesPassed =
    hasIncluded && questionsCleared && isUnlocked && scopeReady
  const confirmationGateNeedsAction =
    confirmation.isError ||
    (confirmation.isSuccess && (!evidenceRecorded || openRequiredCount > 0))
  const confirmationGateLabel = confirmation.isPending
    ? '检查中'
    : confirmation.isError
      ? '读取失败'
      : !evidenceRecorded
        ? '确认状态未知'
        : openRequiredCount === 0
          ? '已清零'
          : `还有 ${openRequiredCount} 条必答未确认`

  const includedRequirements = useMemo(
    () => project.requirements.filter((row) => row.status === 'included'),
    [project.requirements],
  )

  const reviewSummary = useMemo(
    () => packReviewSummary(includedRequirements, draftAdjustments),
    [draftAdjustments, includedRequirements],
  )

  const progressState = useMemo(
    () =>
      buildLockProgressState({
        isApproved,
        pending,
        isRejected,
        hasIncluded,
        allGatesPassed,
        current,
        includedCount: project.included_count,
        revision: project.revision,
        totalHours: project.total_hours,
      }),
    [
      allGatesPassed,
      current,
      hasIncluded,
      isApproved,
      isRejected,
      pending,
      project.included_count,
      project.revision,
      project.total_hours,
    ],
  )

  const action = useMutation({
    mutationFn: async ({
      name,
      review = current,
    }: {
      name: Action
      review?: Review
    }) => {
      if (name !== 'download' && name !== 'internal-word') {
        setApproveBanner(null)
      }
      if ((name === 'download' || name === 'internal-word') && review) {
        await downloadReviewWord(
          project.id,
          review,
          name === 'download' ? 'contract' : 'internal-word',
        )
        return
      }
      const adjustments =
        name === 'approve' ? reviewSummary.packedAdjustments : []
      const decision = await request<ProjectReviewDecisionResponse>(
        name === 'submit' ? path : `${path}/${review?.id}/${name}`,
        {
          method: 'POST',
          body: JSON.stringify({
            comment: comment.trim() || null,
            ...(name === 'approve' ? { adjustments } : {}),
          }),
        },
      )
      if (name === 'approve') {
        const promotedCount =
          typeof decision?.promotion_candidates_created === 'number' &&
          decision.promotion_candidates_created > 0
            ? decision.promotion_candidates_created
            : 0
        setApproveBanner({ promotedCount })
        onPromoted(promotedCount)
      }
      setComment('')
      setDraftAdjustments({})
      await Promise.all(
        [
          reviewsKey(project.id),
          projectKey(project.id),
          ['scope-readiness', project.id],
          ['projects'],
          ['home-projects'],
          ['shell-active-project'],
          ['home-featured-detail', project.id],
          ...(name === 'approve' ? [['candidates']] : []),
        ].map((queryKey) => cache.invalidateQueries({ queryKey })),
      )
    },
    onError: async (error) => {
      if (
        error instanceof ApiError &&
        error.code === 'REQUIRED_QUESTIONS_OPEN'
      ) {
        await cache.invalidateQueries({
          queryKey: ['confirmation-state', project.id],
        })
        locateFirst.current?.()
      }
    },
  })

  const reviewColumns = buildReviewColumns({
    draftAdjustments,
    isPending: action.isPending,
    onOpenAdjust: openAdjustDialog,
  })

  const historyColumns = buildHistoryColumns({
    project,
    isPending: action.isPending,
    mutate: action.mutate,
  })

  return (
    <VStack gap={3}>
      <LockProgressCard project={project} progressState={progressState} />

      <ConfirmationPanel project={project} compact locateRef={locateFirst} />

      {(canSubmit || !project.revision_locked) && (
        <GateCheckCard
          project={project}
          allGatesPassed={allGatesPassed}
          hasIncluded={hasIncluded}
          confirmation={confirmation}
          confirmationGateNeedsAction={confirmationGateNeedsAction}
          confirmationGateLabel={confirmationGateLabel}
          evidenceRecorded={evidenceRecorded}
          openRequiredCount={openRequiredCount}
          isUnlocked={isUnlocked}
          readiness={readiness.data}
          readinessPending={readiness.isPending}
          readinessError={readiness.isError}
          onGoToScope={onNavigateTab ? () => onNavigateTab('scope') : undefined}
        />
      )}

      {current && (
        <ReviewOverviewCard
          current={current}
          project={project}
          onNavigateTab={onNavigateTab}
        />
      )}

      <ReviewDecisionCard
        project={project}
        current={current}
        isRejected={isRejected}
        isApproved={isApproved}
        approveBanner={approveBanner}
        action={action}
        canDecide={canDecide}
        canSubmit={canSubmit}
        allGatesPassed={allGatesPassed}
        allowSubmit={allowSubmit}
        allowPromotions={allowPromotions}
        history={history}
        reviewSummary={reviewSummary}
        includedRequirements={includedRequirements}
        reviewColumns={reviewColumns}
        comment={comment}
        setComment={setComment}
      />

      <ReviewHistoryCard history={history} historyColumns={historyColumns} />

      <AdjustHoursDialog
        editingReq={editingReq}
        dialogInputs={dialogInputs}
        setDialogInputs={setDialogInputs}
        dialogReason={dialogReason}
        setDialogReason={setDialogReason}
        dialogEvaluation={dialogEvaluation}
        draftAdjustments={draftAdjustments}
        closeAdjustDialog={closeAdjustDialog}
        handleResetDialogRow={handleResetDialogRow}
        handleSaveDialog={handleSaveDialog}
      />
    </VStack>
  )
}
