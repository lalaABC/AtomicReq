import { useQuery, useQueryClient } from '@tanstack/react-query'
import {
  downloadReviewWord,
  type ProjectDetail,
  request,
} from '../../api/client'
import { projectKey, reviewsKey } from '../../api/queryKeys'
import { navigate, projectHref } from '../../shell/router'
import { type DraftAdjustment, packReviewSummary } from './reviewAdjustments'
import { useScopeReadiness } from './scope-review/useScopeReadiness'

type WorkspaceReview = {
  id: string
  version: number
  status: string
  total_hours_before: number
  total_hours_after: number | null
  approved_hash?: string | null
}

/** 顶栏主动作：锁版送审 / 核定批准 / 下载合同附件的判定与提交。 */
export function useWorkspaceReviewAction({
  project,
  projectId,
  canSubmit,
  canDecide,
  primaryPending,
  setPrimaryPending,
  setPrimaryError,
  draftAdjustments,
  setDraftAdjustments,
  reviewComment,
  setReviewComment,
  setPromotedCount,
}: {
  project: ProjectDetail
  projectId: string
  canSubmit: boolean
  canDecide: boolean
  primaryPending: boolean
  setPrimaryPending: (pending: boolean) => void
  setPrimaryError: (message: string | null) => void
  draftAdjustments: Record<string, DraftAdjustment>
  setDraftAdjustments: (value: Record<string, DraftAdjustment>) => void
  reviewComment: string
  setReviewComment: (comment: string) => void
  setPromotedCount: (count: number) => void
}) {
  const queryClient = useQueryClient()
  const reviewsQuery = useQuery({
    queryKey: reviewsKey(projectId),
    queryFn: () =>
      request<WorkspaceReview[]>(
        `/projects/${encodeURIComponent(projectId)}/reviews`,
      ),
  })

  const reviewRecord = reviewsQuery.data?.[0] ?? null
  const pendingReview = Boolean(
    reviewRecord &&
      ['submitted', 'pending_approval'].includes(reviewRecord.status),
  )
  const approved =
    project.stage === 'approved' ||
    (project.revision_locked && reviewRecord?.status === 'approved')
  const actionKind: 'submit' | 'approve' | 'download' = approved
    ? 'download'
    : pendingReview
      ? 'approve'
      : 'submit'
  const readiness = useScopeReadiness(projectId, actionKind === 'submit')
  const submitBlockedReason =
    actionKind === 'submit' && readiness.data && !readiness.data.ready
      ? (readiness.data.blockers[0]?.message ??
        '请先完善逻辑、通过闭环审查并完成工时评估')
      : undefined
  const submitScopeReady =
    actionKind !== 'submit' || Boolean(readiness.data?.ready)
  const actionLabel =
    actionKind === 'download'
      ? '下载合同附件'
      : actionKind === 'approve'
        ? '核定并批准'
        : '锁版送审'
  const actionDisabled =
    primaryPending ||
    (actionKind === 'submit' && (!canSubmit || !submitScopeReady)) ||
    (actionKind === 'approve' && !canDecide) ||
    (actionKind === 'download' && !reviewRecord)
  const runPrimaryAction = async () => {
    setPrimaryError(null)
    setPrimaryPending(true)
    try {
      if (actionKind === 'download') {
        if (!reviewRecord) throw new Error('暂无已批准的评审版本')
        await downloadReviewWord(project.id, reviewRecord, 'contract')
        return
      }
      const path = `/projects/${encodeURIComponent(project.id)}/reviews`
      // 与面板批准共用同一份调时草稿与意见；顶栏不再发空 adjustments。
      const summary = packReviewSummary(
        project.requirements.filter((item) => item.status === 'included'),
        draftAdjustments,
      )
      const decision = await request<Record<string, unknown>>(
        actionKind === 'submit' ? path : `${path}/${reviewRecord?.id}/approve`,
        {
          method: 'POST',
          body: JSON.stringify({
            comment: reviewComment.trim() || null,
            ...(actionKind === 'approve'
              ? { adjustments: summary.packedAdjustments }
              : {}),
          }),
        },
      )
      setDraftAdjustments({})
      setReviewComment('')
      const promoted = Number(decision?.promotion_candidates_created ?? 0)
      await Promise.all(
        [
          reviewsKey(project.id),
          projectKey(project.id),
          ['scope-readiness', project.id],
          ['projects'],
          ['candidates'],
        ].map((key) => queryClient.invalidateQueries({ queryKey: key })),
      )
      if (promoted > 0) {
        setPromotedCount(promoted)
        navigate(projectHref(project.id, 'review'))
      }
    } catch (error) {
      setPrimaryError(
        error instanceof Error ? error.message : '操作失败，请稍后重试',
      )
    } finally {
      setPrimaryPending(false)
    }
  }

  return {
    reviewRecord,
    actionKind,
    actionLabel,
    actionDisabled,
    actionTooltip: submitBlockedReason,
    runPrimaryAction,
  }
}
