import { Button, Icon, StatusDot } from '@astryxdesign/core'
import { Popover } from '@astryxdesign/core/Popover'
import { Spinner } from '@astryxdesign/core/Spinner'
import { useToast } from '@astryxdesign/core/Toast'
import { VisuallyHidden } from '@astryxdesign/core/VisuallyHidden'
import { DocumentMagnifyingGlassIcon } from '@heroicons/react/24/outline'
import {
  useIsMutating,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { useEffect, useId, useMemo, useRef, useState } from 'react'
import type { ProjectDetail } from '../../../api/client'
import {
  type ClosureReviewResult,
  closureReviewErrorMessage,
  fetchClosureReview,
} from '../../../api/closureReview'
import { projectKey } from '../../../api/queryKeys'
import {
  type BatchEstimateResult,
  estimatePendingGreenfield,
  runReviewAndEstimate,
} from '../../../api/scopeReadiness'
import { toneDotVariant } from '../../../shared/ui'
import { ClosureReviewDrawer } from './ClosureReviewDrawer'
import { ClosureStatusPopoverContent } from './ClosureStatusPopover'
import type { ClosureStatusKind } from './closureSignals'
import {
  closureLiveMessage,
  closureResultAnnouncement,
  closureStatusPresentation,
  closureTriggerSpec,
  includedRequirementsOf,
} from './closureSignals'
import { useScopeReadiness } from './useScopeReadiness'

export type ScopeClosureReviewProps = {
  project: ProjectDetail
  hasQuestions: boolean
  onLocateRequirement: (id: string) => void
  onContinueToPrototype?: () => void
}

type ReviewVariables = {
  projectId: string
  projectVersion: string
  queryKey: readonly unknown[]
  extraInstruction?: string
}

type ClosureAnnouncement = {
  message: string
  projectId: string
  projectVersion: string
}

export type ScopeClosureSessionState = {
  project: ProjectDetail
  hasQuestions: boolean
  isOpen: boolean
  onOpenChange: (open: boolean) => void
  statusId: string
  liveId: string
  alertId: string
  displayData: ClosureReviewResult | undefined
  displayIssuesCount: number
  isLoading: boolean
  isSaving: boolean
  isReviewing: boolean
  isEstimating: boolean
  isEmpty: boolean
  pendingEstimateCount: number
  lastEstimation: BatchEstimateResult | null
  estimationError: unknown
  statusKind: ClosureStatusKind
  presentation: ReturnType<typeof closureStatusPresentation>
  liveMessage: string
  errorLive: string
  loadError: unknown
  reviewError: unknown
  retryLoad: () => void
  startReview: () => void
  estimatePending: () => void
  extraInstruction: string
  onExtraInstructionChange: (val: string) => void
  locateRequirement: (id: string) => void
  continueToPrototype?: () => void
}

export function useScopeClosureReview({
  project,
  hasQuestions,
  onLocateRequirement,
  onContinueToPrototype,
}: ScopeClosureReviewProps): ScopeClosureSessionState {
  const queryClient = useQueryClient()
  const toast = useToast()
  const editKey = ['scope-review-edit', project.id]
  const isSaving = useIsMutating({ mutationKey: editKey }) > 0
  const [isOpen, setIsOpen] = useState(false)
  const isOpenRef = useRef(isOpen)
  isOpenRef.current = isOpen
  const [extraInstruction, setExtraInstruction] = useState('')
  const [lastEstimation, setLastEstimation] =
    useState<BatchEstimateResult | null>(null)
  const [announcement, setAnnouncement] = useState<ClosureAnnouncement | null>(
    null,
  )
  const statusId = useId()
  const liveId = `${statusId}-live`
  const alertId = `${statusId}-alert`

  const onContinueRef = useRef(onContinueToPrototype)
  onContinueRef.current = onContinueToPrototype

  const includedRequirements = useMemo(
    () => includedRequirementsOf(project.requirements),
    [project.requirements],
  )
  const isEmpty = includedRequirements.length === 0
  const projectVersion = [
    project.updated_at ?? '',
    project.revision,
    project.revision_locked,
    project.approved_hash ?? '',
    project.included_count,
    project.total_hours,
    project.requirements.length,
  ].join('|')
  const closureQueryKey = [
    'scope-closure-review',
    project.id,
    projectVersion,
  ] as const

  const closureQuery = useQuery({
    queryKey: closureQueryKey,
    queryFn: ({ signal }) => fetchClosureReview(project.id, signal),
    retry: 0,
    staleTime: 0,
    refetchOnMount: 'always',
    refetchOnWindowFocus: true,
    placeholderData: (previous, previousQuery) =>
      previousQuery?.queryKey[1] === project.id ? previous : undefined,
  })

  const readinessQuery = useScopeReadiness(project.id)

  const currentProjectRef = useRef({
    projectId: project.id,
    projectVersion,
  })
  if (currentProjectRef.current.projectId !== project.id) {
    currentProjectRef.current = {
      projectId: project.id,
      projectVersion,
    }
  } else {
    currentProjectRef.current.projectVersion = projectVersion
  }

  const runReview = useMutation({
    mutationFn: (variables: ReviewVariables) =>
      runReviewAndEstimate(variables.projectId, {
        extraInstruction: variables.extraInstruction,
      }),
    onMutate: (variables) => {
      setLastEstimation(null)
      setAnnouncement({
        message: '正在执行逻辑闭环审查与共创工时评估…',
        projectId: variables.projectId,
        projectVersion: variables.projectVersion,
      })
    },
    onSuccess: (result, variables) => {
      const current = currentProjectRef.current
      if (current.projectId !== variables.projectId) return
      if (current.projectVersion !== variables.projectVersion) {
        setAnnouncement({
          message:
            '方案在审查期间发生变化，本次结果不作为当前结论，请重新审查。',
          projectId: variables.projectId,
          projectVersion: '*',
        })
        void Promise.all([
          queryClient.invalidateQueries({
            queryKey: ['scope-closure-review', variables.projectId],
          }),
          queryClient.invalidateQueries({
            queryKey: ['scope-readiness', variables.projectId],
          }),
        ])
        return
      }
      queryClient.setQueryData(variables.queryKey, result)
      queryClient.setQueryData(
        ['scope-readiness', variables.projectId],
        result.readiness,
      )
      setLastEstimation(result.estimation)
      if (result.estimation && result.estimation.estimated_count > 0) {
        void Promise.all([
          queryClient.invalidateQueries({
            queryKey: projectKey(variables.projectId),
          }),
          queryClient.invalidateQueries({ queryKey: ['projects'] }),
        ])
      }
      setAnnouncement({
        message: closureResultAnnouncement(result),
        projectId: variables.projectId,
        projectVersion: variables.projectVersion,
      })
      if (!isOpenRef.current && result.status !== 'stale' && result.review) {
        const verdict = result.review.verdict
        const issueCount = result.review.issues.length
        const toastId = `closure-${variables.projectId}`
        const pendingEst = result.readiness?.pending_estimate_count ?? 0
        if (verdict === 'closed' && pendingEst === 0) {
          const estCount = result.estimation?.estimated_count ?? 0
          const dismiss = toast({
            body:
              estCount > 0
                ? `逻辑已闭环，已评估 ${estCount} 项共创工时，可生成原型`
                : '逻辑已闭环且工时已完备，可直接生成页面原型',
            type: 'info',
            uniqueID: toastId,
            endContent: onContinueRef.current ? (
              <Button
                label="生成原型"
                size="sm"
                variant="ghost"
                onClick={() => {
                  dismiss()
                  onContinueRef.current?.()
                }}
              />
            ) : undefined,
          })
        } else if (verdict === 'closed' && pendingEst > 0) {
          const dismiss = toast({
            body: `逻辑已闭环，仍有 ${pendingEst} 项共创工时待重试评估`,
            type: 'error',
            uniqueID: toastId,
            endContent: (
              <Button
                label="查看重试"
                size="sm"
                variant="ghost"
                onClick={() => {
                  dismiss()
                  setIsOpen(true)
                }}
              />
            ),
          })
        } else {
          const dismiss = toast({
            body:
              verdict === 'gaps'
                ? `审查发现 ${issueCount > 0 ? issueCount : '多'} 处逻辑缺口，请补齐后复审`
                : '审查发现部分依据不足，请补充后复审',
            type: 'info',
            uniqueID: toastId,
            endContent: (
              <Button
                label="立即补齐"
                size="sm"
                variant="ghost"
                onClick={() => {
                  dismiss()
                  setIsOpen(true)
                }}
              />
            ),
          })
        }
      }
    },
    onError: (error, variables) => {
      if (variables.projectId !== currentProjectRef.current.projectId) {
        return
      }
      const msg = closureReviewErrorMessage(error)
      setAnnouncement({
        message: `逻辑审查失败：${msg}`,
        projectId: variables.projectId,
        projectVersion: variables.projectVersion,
      })
      if (!isOpenRef.current) {
        const dismiss = toast({
          body: `逻辑审查失败：${msg}`,
          type: 'error',
          uniqueID: `closure-${variables.projectId}`,
          endContent: (
            <Button
              label="查看"
              size="sm"
              variant="ghost"
              onClick={() => {
                dismiss()
                setIsOpen(true)
              }}
            />
          ),
        })
      }
    },
  })

  const estimatePendingMutation = useMutation({
    mutationFn: (targetProjectId: string) =>
      estimatePendingGreenfield(targetProjectId),
    onMutate: () => {
      setLastEstimation(null)
    },
    onSuccess: async (result, targetProjectId) => {
      setLastEstimation(result)
      queryClient.setQueryData(
        ['scope-readiness', targetProjectId],
        result.readiness,
      )
      await Promise.all([
        queryClient.invalidateQueries({
          queryKey: projectKey(targetProjectId),
        }),
        queryClient.invalidateQueries({ queryKey: ['projects'] }),
      ])
    },
  })

  const reviewMatchesCurrentProject =
    runReview.variables?.projectId === project.id &&
    runReview.variables?.projectVersion === projectVersion
  const isReviewingCurrentProject = runReview.isPending
  const reviewFailedForCurrentProject =
    runReview.isError && reviewMatchesCurrentProject
  const displayData = closureQuery.data
  const displayIssues = displayData?.review?.issues ?? []
  const isLoading =
    closureQuery.isPlaceholderData || (!displayData && closureQuery.isPending)

  const statusKind: ClosureStatusKind = isReviewingCurrentProject
    ? 'reviewing'
    : closureQuery.isError || reviewFailedForCurrentProject
      ? 'error'
      : isLoading
        ? 'loading'
        : displayData?.status === 'stale'
          ? 'stale'
          : !displayData || displayData.status === 'unreviewed'
            ? isEmpty
              ? 'empty'
              : 'unreviewed'
            : (displayData.review?.verdict ?? 'insufficient')

  const pendingEstimateCount = readinessQuery.data?.pending_estimate_count ?? 0
  const presentation = closureStatusPresentation(
    statusKind,
    displayIssues.length,
    pendingEstimateCount,
  )
  const activeAnnouncement =
    announcement &&
    announcement.projectId === project.id &&
    (announcement.projectVersion === '*' ||
      announcement.projectVersion === projectVersion)
      ? announcement.message
      : ''
  const liveMessage =
    activeAnnouncement || closureLiveMessage(statusKind, displayIssues.length)
  const errorLive =
    statusKind === 'error'
      ? reviewFailedForCurrentProject && runReview.error
        ? closureReviewErrorMessage(runReview.error)
        : closureQuery.error
          ? closureReviewErrorMessage(closureQuery.error)
          : ''
      : ''

  const retryLoad = () => {
    setAnnouncement(null)
    void closureQuery.refetch()
  }

  const handleOpenChange = (open: boolean) => {
    setIsOpen(open)
    if (open && !runReview.isPending) {
      setAnnouncement(null)
      void closureQuery.refetch()
    }
  }

  const startReview = () => {
    if (
      project.revision_locked ||
      isEmpty ||
      runReview.isPending ||
      estimatePendingMutation.isPending ||
      queryClient.isMutating({ mutationKey: editKey })
    ) {
      return
    }
    runReview.mutate({
      projectId: project.id,
      projectVersion,
      queryKey: closureQueryKey,
      extraInstruction: extraInstruction.trim() || undefined,
    })
  }

  const estimatePending = () => {
    if (
      project.revision_locked ||
      isEmpty ||
      runReview.isPending ||
      estimatePendingMutation.isPending
    ) {
      return
    }
    estimatePendingMutation.mutate(project.id)
  }

  const locateRequirement = (id: string) => {
    const requirement = includedRequirements.find((row) => row.id === id)
    onLocateRequirement(id)
    setAnnouncement({
      message: requirement
        ? `已定位到需求「${requirement.name}」。`
        : '已定位到关联需求。',
      projectId: project.id,
      projectVersion,
    })
    setIsOpen(false)
  }

  const continueToPrototype = onContinueToPrototype
    ? () => {
        setIsOpen(false)
        onContinueToPrototype()
      }
    : undefined

  return {
    project,
    hasQuestions,
    isOpen,
    onOpenChange: handleOpenChange,
    statusId,
    liveId,
    alertId,
    displayData,
    displayIssuesCount: displayIssues.length,
    isLoading,
    isSaving,
    isReviewing: isReviewingCurrentProject,
    isEstimating: estimatePendingMutation.isPending,
    isEmpty,
    pendingEstimateCount,
    lastEstimation,
    estimationError: estimatePendingMutation.error,
    statusKind,
    presentation,
    liveMessage,
    errorLive,
    loadError: closureQuery.error,
    reviewError: reviewFailedForCurrentProject ? runReview.error : null,
    retryLoad,
    startReview,
    estimatePending,
    extraInstruction,
    onExtraInstructionChange: setExtraInstruction,
    locateRequirement,
    continueToPrototype,
  }
}

export function ScopeClosureReviewView({
  session,
}: {
  session: ScopeClosureSessionState
}) {
  const [popoverOpen, setPopoverOpen] = useState(false)
  const spec = closureTriggerSpec({
    statusKind: session.statusKind,
    displayIssuesCount: session.displayIssuesCount,
    summary: session.displayData?.review?.summary?.trim(),
    pendingEstimateCount: session.pendingEstimateCount,
  })
  const showDot =
    session.statusKind !== 'unreviewed' && session.statusKind !== 'empty'
  const isBusy =
    session.statusKind === 'loading' || session.statusKind === 'reviewing'

  useEffect(() => {
    if (!spec.hasPopover || session.isOpen) {
      setPopoverOpen(false)
    }
  }, [spec.hasPopover, session.isOpen])

  const triggerIcon = isBusy ? (
    <Spinner size="sm" />
  ) : showDot ? (
    <StatusDot
      variant={toneDotVariant(session.presentation.variant)}
      label="质检状态"
    />
  ) : (
    <Icon icon={DocumentMagnifyingGlassIcon} size="sm" />
  )

  const triggerButton = (
    <Button
      label={spec.label}
      size="sm"
      variant={spec.variant}
      icon={triggerIcon}
      tooltip={spec.tooltip}
      aria-haspopup="dialog"
      aria-expanded={spec.hasPopover ? popoverOpen : session.isOpen}
      aria-describedby={session.liveId}
      onClick={spec.hasPopover ? undefined : () => session.onOpenChange(true)}
    />
  )

  const popoverContent = (
    <ClosureStatusPopoverContent
      statusKind={session.statusKind}
      pendingEstimateCount={session.pendingEstimateCount}
      summary={session.displayData?.review?.summary}
      reviewedAt={session.displayData?.review?.reviewed_at}
      displayIssuesCount={session.displayIssuesCount}
      revisionLocked={session.project.revision_locked}
      onClosePopover={() => setPopoverOpen(false)}
      onOpenDrawer={() => session.onOpenChange(true)}
      onStartReview={session.startReview}
      onEstimatePending={session.estimatePending}
      onContinueToPrototype={session.continueToPrototype}
    />
  )

  return (
    <>
      {spec.hasPopover ? (
        <Popover
          isOpen={popoverOpen}
          onOpenChange={setPopoverOpen}
          placement="below"
          alignment="end"
          width={320}
          padding={3}
          label={
            session.statusKind === 'closed'
              ? session.pendingEstimateCount > 0
                ? '逻辑已闭环 · 待评估工时'
                : '逻辑已闭环 · 已评估'
              : '方案口径已更新，待复审评估'
          }
          content={popoverContent}
        >
          {triggerButton}
        </Popover>
      ) : (
        triggerButton
      )}
      <VisuallyHidden
        as="div"
        id={session.liveId}
        role="status"
        aria-live="polite"
        aria-atomic="true"
      >
        {session.liveMessage}
      </VisuallyHidden>
      {session.errorLive && (
        <VisuallyHidden
          as="div"
          id={session.alertId}
          role="alert"
          aria-live="assertive"
          aria-atomic="true"
        >
          {`方案逻辑审查失败：${session.errorLive}`}
        </VisuallyHidden>
      )}

      <ClosureReviewDrawer
        project={session.project}
        hasQuestions={session.hasQuestions}
        isOpen={session.isOpen}
        onOpenChange={session.onOpenChange}
        data={session.displayData}
        isSaving={session.isSaving}
        isLoading={session.isLoading}
        loadError={session.loadError}
        reviewError={session.reviewError}
        isReviewing={session.isReviewing}
        isEmpty={session.isEmpty}
        pendingEstimateCount={session.pendingEstimateCount}
        isEstimating={session.isEstimating}
        estimationError={session.estimationError}
        lastEstimation={session.lastEstimation}
        onRetryLoad={session.retryLoad}
        onStartReview={session.startReview}
        onEstimatePending={session.estimatePending}
        extraInstruction={session.extraInstruction}
        onExtraInstructionChange={session.onExtraInstructionChange}
        onLocateRequirement={session.locateRequirement}
        onContinueToPrototype={session.continueToPrototype}
      />
    </>
  )
}

export function ScopeClosureReview(props: ScopeClosureReviewProps) {
  const session = useScopeClosureReview(props)
  return <ScopeClosureReviewView key={props.project.id} session={session} />
}
