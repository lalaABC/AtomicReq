import { Button, HStack } from '@astryxdesign/core'
import type { ProjectDetail, UserInfo } from '../../api/client'
import { canManageAiHub, canViewAssets } from '../../auth/permissions'
import {
  atomsHref,
  navigate,
  projectHref,
  type WorkspaceTab,
} from '../../shell/router'
import { QUICK_REWRITES } from './agent-panel/constants'
import { runErrorText } from './agent-panel/helpers'
import type { AssemblyRuns } from './agent-panel/useAssemblyRuns'
import type { CandidateReview } from './agent-panel/useCandidateReview'
import type { ChatComposerState } from './agent-panel/useChatComposer'
import type { ConfirmationQuestions } from './agent-panel/useConfirmationQuestions'
import type { ProjectRequirements } from './agent-panel/useProjectRequirements'
import { ProjectArtifactsPanel } from './ProjectArtifactsPanel'
import { ProjectPrototypePanel } from './ProjectPrototypePanel'
import { ProjectScopeViews } from './ProjectScopeViews'
import { ReviewPanel } from './ReviewPanel'
import type { DraftAdjustment } from './reviewAdjustments'

/** 工作台右侧主视图：按当前页签渲染范围/原型/资产/评审。 */
export function WorkspaceCanvas({
  project,
  effectiveTab,
  demoMode,
  user,
  allowChat,
  allowScopeEdit,
  allowPromotions,
  promotedCount,
  setPromotedCount,
  draftAdjustments,
  setDraftAdjustments,
  reviewComment,
  setReviewComment,
  composer,
  runs,
  review,
  confirmation,
  requirements,
  userId,
  setActionError,
}: {
  project: ProjectDetail
  effectiveTab: WorkspaceTab
  demoMode: boolean
  user: UserInfo
  allowChat: boolean
  allowScopeEdit: boolean
  allowPromotions: boolean
  promotedCount: number
  setPromotedCount: (count: number) => void
  draftAdjustments: Record<string, DraftAdjustment>
  setDraftAdjustments: (
    value:
      | Record<string, DraftAdjustment>
      | ((
          prev: Record<string, DraftAdjustment>,
        ) => Record<string, DraftAdjustment>),
  ) => void
  reviewComment: string
  setReviewComment: (comment: string) => void
  composer: ChatComposerState
  runs: AssemblyRuns
  review: CandidateReview
  confirmation: ConfirmationQuestions
  requirements: ProjectRequirements
  userId: string
  setActionError: (message: string | null) => void
}) {
  const latestRun = runs.runs[0] ?? null
  const isClarifyingPhase = (
    run: typeof latestRun | typeof runs.selectedRun,
  ): boolean => {
    if (!run) return false
    const phase = (run.intent as { phase?: string } | null | undefined)?.phase
    return run.status === 'clarifying' || phase === 'clarify'
  }
  const latestRunStatus = isClarifyingPhase(latestRun)
    ? 'clarifying'
    : (latestRun?.status ?? null)
  const isClarifying =
    confirmation.pendingConfirmCount > 0 ||
    isClarifyingPhase(latestRun) ||
    isClarifyingPhase(runs.selectedRun)

  // F7：空轮次引导——澄清轮次不误报「本轮没有可用候选」；其余空轮次保留「改写/手工/标准库」三条出路。
  const scopeEmptyState =
    !isClarifying &&
    runs.selectedRun &&
    !runs.selectedRunQuery.isPending &&
    runs.candidates.length === 0
      ? {
          title: '本轮没有可用候选',
          description: `${runErrorText(runs.selectedRun.error)}。尝试换成「动作 + 业务对象 + 补充信息」的描述。`,
          actions: (
            <HStack gap={1} wrap="wrap" hAlign="center">
              <Button
                label="改写为新增订单"
                variant="secondary"
                size="sm"
                onClick={() => composer.setText(QUICK_REWRITES[0].text)}
              />
              <Button
                label="手工指定"
                variant="secondary"
                size="sm"
                onClick={() =>
                  composer.openManual(runs.selectedRun?.input_text ?? '')
                }
              />
              {canViewAssets(user) && (
                <Button
                  label="去标准功能库"
                  variant="secondary"
                  size="sm"
                  onClick={() => navigate(atomsHref())}
                />
              )}
            </HStack>
          ),
        }
      : undefined

  return effectiveTab === 'mindmap' ? (
    <ProjectScopeViews project={project} view="mindmap" demoMode={demoMode} />
  ) : effectiveTab === 'doc' ? (
    <ProjectScopeViews
      project={project}
      view="doc"
      demoMode={demoMode}
      promoteSuccessName={requirements.promoteSuccessName}
      onDismissPromote={() => requirements.dismissPromoteSuccess()}
    />
  ) : effectiveTab === 'proto' ? (
    <ProjectPrototypePanel
      project={project}
      demoMode={demoMode || !allowScopeEdit}
      canConfigureAi={canManageAiHub(user)}
    />
  ) : effectiveTab === 'artifacts' ? (
    <ProjectArtifactsPanel projectId={project.id} />
  ) : effectiveTab === 'review' ? (
    <ReviewPanel
      project={project}
      user={user}
      promotedCount={promotedCount}
      onPromoted={setPromotedCount}
      draftAdjustments={draftAdjustments}
      setDraftAdjustments={setDraftAdjustments}
      comment={reviewComment}
      setComment={setReviewComment}
      onNavigateTab={(nextTab) => navigate(projectHref(project.id, nextTab))}
    />
  ) : (
    <ProjectScopeViews
      project={project}
      view="scope"
      demoMode={demoMode}
      composer={allowChat ? composer : undefined}
      review={allowScopeEdit ? review : undefined}
      confirmation={{
        data: confirmation.data,
        pendingConfirmCount: confirmation.pendingConfirmCount,
      }}
      latestRunStatus={latestRunStatus}
      requirementActions={
        allowScopeEdit
          ? {
              deletingId: requirements.deletingReqId,
              promotingId: requirements.promotingReqId,
              onEdit: requirements.openEditRequirement,
              onDelete: requirements.deleteRequirement,
              onPromote: allowPromotions
                ? requirements.promoteRequirement
                : undefined,
            }
          : undefined
      }
      onAddRequirementForPage={
        allowScopeEdit ? requirements.openAddReqForPage : undefined
      }
      onAddRequirement={
        allowScopeEdit ? requirements.openAddReqDialog : undefined
      }
      userId={userId}
      setActionError={setActionError}
      promoteSuccessName={requirements.promoteSuccessName}
      onDismissPromote={() => requirements.dismissPromoteSuccess()}
      emptyState={allowChat ? scopeEmptyState : undefined}
    />
  )
}
