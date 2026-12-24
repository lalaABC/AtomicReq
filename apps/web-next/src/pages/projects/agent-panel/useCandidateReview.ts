import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  type AssemblyCandidate,
  listProjectPendingCandidates,
  type ProjectDetail,
  type ProjectRequirement,
  reviewAssemblyCandidate,
} from '../../../api/client'
import { agentReviewQueueKey, projectKey } from '../../../api/queryKeys'
import { computeMergeDiff, planMergeSync } from './helpers'

export type CandidateReview = {
  pendingCandidates: AssemblyCandidate[]
  reviewingId: string | null
  onReview: (
    candidate: AssemblyCandidate,
    decision: 'approve' | 'reject',
  ) => void
  onSupplement: (candidate: AssemblyCandidate) => void
  onSubmitSupplement: () => void
  directApprove: (candidate: AssemblyCandidate) => void
  slotCandidate: AssemblyCandidate | null
  slotValues: Record<string, string>
  setSlotValue: (slot: string, value: string) => void
  closeSupplement: () => void
  approvingAll: boolean
  mergeDiff: ReturnType<typeof computeMergeDiff>
  mergeDiffOpen: boolean
  setMergeDiffOpen: (open: boolean) => void
  onApproveAll: () => void
  handleConfirmMergeDiff: () => Promise<void>
}

export function useCandidateReview({
  project,
  includedRequirements,
  selectedRunId,
  setActionError,
}: {
  project: ProjectDetail
  includedRequirements: ProjectRequirement[]
  selectedRunId: string | null
  setActionError: (message: string | null) => void
}): CandidateReview {
  const queryClient = useQueryClient()
  const [reviewingId, setReviewingId] = useState<string | null>(null)
  const [slotCandidate, setSlotCandidate] = useState<AssemblyCandidate | null>(
    null,
  )
  const [slotValues, setSlotValues] = useState<Record<string, string>>({})
  const [approvingAll, setApprovingAll] = useState(false)
  const [mergeDiffOpen, setMergeDiffOpen] = useState(false)

  // 项目级待审池：跨全部轮次的未采纳候选，清单不再随选中轮次重画。
  const poolQuery = useQuery({
    queryKey: agentReviewQueueKey(project.id),
    queryFn: () => listProjectPendingCandidates(project.id),
  })
  // 过滤结果保持引用稳定，消息项 memo 才能跳过无关重渲染
  const pendingCandidates = useMemo(
    () =>
      (poolQuery.data ?? []).filter(
        (c) => c.status === 'pending_review' || c.status === 'review_required',
      ),
    [poolQuery.data],
  )

  const reviewMutation = useMutation({
    mutationFn: ({
      candidate,
      decision,
      slotValues: values,
      force,
      excludeFromScope,
      note,
    }: {
      candidate: AssemblyCandidate
      decision: 'approve' | 'reject'
      slotValues?: Record<string, string>
      force?: boolean
      excludeFromScope?: boolean
      note?: string
    }) =>
      reviewAssemblyCandidate({
        candidateId: candidate.id,
        decision,
        slotValues: values,
        force,
        excludeFromScope,
        note,
      }),
    onMutate: () => {
      setActionError(null)
    },
    onSuccess: async () => {
      setReviewingId(null)
      setSlotCandidate(null)
      setSlotValues({})
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ['assembly-run', selectedRunId],
        }),
        queryClient.invalidateQueries({
          queryKey: ['assembly-runs', project.id],
        }),
        queryClient.invalidateQueries({
          queryKey: agentReviewQueueKey(project.id),
        }),
        queryClient.invalidateQueries({ queryKey: projectKey(project.id) }),
      ])
    },
    onError: (error) => {
      setReviewingId(null)
      setActionError(error instanceof Error ? error.message : '候选处理失败')
    },
  })

  const onReview = (
    candidate: AssemblyCandidate,
    decision: 'approve' | 'reject',
    excludeFromScope = false,
    note?: string,
  ) => {
    setReviewingId(candidate.id)
    reviewMutation.mutate({ candidate, decision, excludeFromScope, note })
  }

  const onSupplement = (candidate: AssemblyCandidate) => {
    const initial: Record<string, string> = {}
    for (const slot of candidate.missing_slots ?? []) {
      if (slot.startsWith('config:')) {
        const key = slot.slice('config:'.length)
        const value = candidate.proposed_config?.[key]
        initial[slot] = Array.isArray(value)
          ? value.join(', ')
          : value
            ? String(value)
            : ''
      } else {
        initial[slot] = ''
      }
    }
    setSlotValues(initial)
    setSlotCandidate(candidate)
  }

  const onSubmitSupplement = () => {
    if (!slotCandidate) return
    const cleaned: Record<string, string> = {}
    for (const [key, val] of Object.entries(slotValues)) {
      const trimmed = val.trim()
      if (trimmed) cleaned[key] = trimmed
    }
    setReviewingId(slotCandidate.id)
    reviewMutation.mutate({
      candidate: slotCandidate,
      decision: 'approve',
      slotValues: cleaned,
      force: true,
    })
  }

  const directApprove = (candidate: AssemblyCandidate) => {
    setReviewingId(candidate.id)
    reviewMutation.mutate({
      candidate,
      decision: 'approve',
      force: true,
    })
  }

  const mergeDiff = useMemo(
    () => computeMergeDiff(pendingCandidates, includedRequirements),
    [pendingCandidates, includedRequirements],
  )

  const handleConfirmMergeDiff = async () => {
    if (approvingAll || project.revision_locked) return
    if (mergeDiff.entries.length === 0) {
      setMergeDiffOpen(false)
      return
    }
    setApprovingAll(true)
    setActionError(null)
    try {
      // 只采纳本次新增项：判重项留在待审池，由人工逐条处理，批量同步不替用户拒绝。
      const plan = planMergeSync(mergeDiff)
      for (const cand of plan.approve) {
        await reviewAssemblyCandidate({
          candidateId: cand.id,
          decision: 'approve',
          force: true,
        })
      }
      setMergeDiffOpen(false)
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: ['assembly-run', selectedRunId],
        }),
        queryClient.invalidateQueries({
          queryKey: ['assembly-runs', project.id],
        }),
        queryClient.invalidateQueries({
          queryKey: agentReviewQueueKey(project.id),
        }),
        queryClient.invalidateQueries({ queryKey: projectKey(project.id) }),
        queryClient.invalidateQueries({ queryKey: ['projects'] }),
      ])
    } catch (error) {
      setActionError(
        error instanceof Error ? error.message : '同步至方案清单失败',
      )
    } finally {
      setApprovingAll(false)
    }
  }

  const onApproveAll = () => {
    if (approvingAll || project.revision_locked) return
    if (mergeDiff.skipped.length === 0) {
      void handleConfirmMergeDiff()
    } else {
      setMergeDiffOpen(true)
    }
  }

  return {
    pendingCandidates,
    reviewingId,
    onReview,
    onSupplement,
    onSubmitSupplement,
    directApprove,
    slotCandidate,
    slotValues,
    setSlotValue: (slot, value) =>
      setSlotValues((previous) => ({ ...previous, [slot]: value })),
    closeSupplement: () => {
      setSlotCandidate(null)
      setSlotValues({})
    },
    approvingAll,
    mergeDiff,
    mergeDiffOpen,
    setMergeDiffOpen,
    onApproveAll,
    handleConfirmMergeDiff,
  }
}
