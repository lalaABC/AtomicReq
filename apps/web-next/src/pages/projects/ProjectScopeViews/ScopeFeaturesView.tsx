import { Divider, VStack } from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useEffect, useMemo, useState } from 'react'
import {
  type ConfirmationQuestionState,
  listProjectPendingCandidates,
  type ProjectDetail,
  request,
} from '../../../api/client'
import { agentReviewQueueKey, projectKey } from '../../../api/queryKeys'
import { navigate, projectHref } from '../../../shell/router'
import { FlowListPanel } from '../agent-panel/FlowListPanel'
import { RuleListPanel } from '../agent-panel/RuleListPanel'
import type { CandidateReview } from '../agent-panel/useCandidateReview'
import type { ChatComposerState } from '../agent-panel/useChatComposer'
import { useCustomAssets } from '../agent-panel/useCustomAssets'
import { useProjectFlows } from '../agent-panel/useProjectFlows'
import { useScopeDerived } from '../agent-panel/useScopeDerived'
import type { ScopeViewState } from '../agent-panel/useScopeViewState'
import type { PageChannel } from '../pageListModel'
import { RequirementDetailDrawer } from '../RequirementDetailDrawer'
import { ScopeTreePanel } from '../ScopeTreePanel'
import { useScopeClosureReview } from '../scope-review/ScopeClosureReview'
import { useScopeReadiness } from '../scope-review/useScopeReadiness'
import type { ScopeTreeRequirementActions } from '../scope-tree-panel/types'
import { countIncludedPrototypePages } from '../scopeTreeModel'
import { useScopeTree } from '../useScopeTree'
import { HoursView } from './HoursView'
import { RecycleDrawer } from './RecycleDrawer'
import { ScopeClarifyGate } from './ScopeClarifyGate'
import { ScopeExportErrorBanner } from './ScopeExportErrorBanner'
import { ScopeFeaturesToolbar } from './ScopeFeaturesToolbar'

const EMPTY_CONFIRMATIONS: ConfirmationQuestionState[] = []

export type ScopeCategory = 'features' | 'flows' | 'rules' | 'hours'

export function ScopeFeaturesView({
  project,
  demoMode,
  composer,
  review,
  confirmation,
  latestRunStatus,
  requirementActions,
  onAddRequirementForPage,
  onAddRequirement,
  userId,
  setActionError,
  viewState,
  emptyState,
  category,
  onCategoryChange,
  onNoticeChange,
  exportError,
  onExportErrorChange,
}: {
  project: ProjectDetail
  demoMode: boolean
  composer?: Pick<
    ChatComposerState,
    'submit' | 'sending' | 'fillPromptIntoComposer'
  >
  requirementActions?: ScopeTreeRequirementActions
  onAddRequirementForPage?: (page: {
    module: string
    name: string
    channel: PageChannel
  }) => void
  onAddRequirement?: () => void
  userId?: string
  setActionError?: (message: string | null) => void
  viewState: ScopeViewState
  emptyState?: { title: string; description: string; actions?: ReactNode }
  confirmation?: {
    data: ConfirmationQuestionState[]
    pendingConfirmCount: number
  }
  latestRunStatus?: string | null
  review?: Pick<
    CandidateReview,
    | 'pendingCandidates'
    | 'approvingAll'
    | 'reviewingId'
    | 'onReview'
    | 'directApprove'
    | 'onSupplement'
    | 'onApproveAll'
  >
  category: ScopeCategory
  onCategoryChange: (value: ScopeCategory) => void
  onNoticeChange: (value: string | null) => void
  exportError: string | null
  onExportErrorChange: (value: string | null) => void
}) {
  const queryClient = useQueryClient()
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [bypassClarifyGate, setBypassClarifyGate] = useState(false)
  // B8: 演示开关切换时关闭需求详情抽屉，避免残留在其它画布上；切换视图时本组件卸载，抽屉随之关闭。
  // biome-ignore lint/correctness/useExhaustiveDependencies: demoMode 是切换触发器，effect 体只做重置
  useEffect(() => {
    setSelectedId(null)
  }, [demoMode])
  const selectedRequirement =
    project.requirements.find((item) => item.id === selectedId) ?? null
  const [recycleOpen, setRecycleOpen] = useState(false)

  const custom = useCustomAssets({
    project,
    userId: userId ?? '',
    submit: async (raw?: string) => {
      if (composer && raw) await composer.submit(raw)
    },
  })
  const flows = useProjectFlows({
    projectId: project.id,
    setActionError: setActionError ?? (() => undefined),
  })
  // 候选池由工作台左栏共用同一 queryKey：左栏采纳后这里同步刷新。
  const pendingQuery = useQuery({
    queryKey: agentReviewQueueKey(project.id),
    queryFn: () => listProjectPendingCandidates(project.id),
  })
  const tree = useScopeTree({
    project,
    pendingCandidates: pendingQuery.data,
    demoMode,
  })
  const includedRequirements = useMemo(
    () => project.requirements.filter((req) => req.status === 'included'),
    [project.requirements],
  )
  const derived = useScopeDerived({
    project,
    includedRequirements,
    pendingCandidateCount: review?.pendingCandidates.length ?? 0,
    projectFlowCount: flows.flows.length,
    customRules: custom.customRules,
  })
  const excludedRequirements = useMemo(
    () => project.requirements.filter((item) => item.status !== 'included'),
    [project.requirements],
  )
  const fallbackConfirmationQuery = useQuery({
    queryKey: ['confirmation', project.id],
    queryFn: () =>
      request<ConfirmationQuestionState[]>(
        `/projects/${project.id}/confirmation-questions`,
      ),
    enabled: !confirmation,
  })
  const confirmationData =
    confirmation?.data ?? fallbackConfirmationQuery.data ?? EMPTY_CONFIRMATIONS
  const pendingConfirmCount =
    confirmation?.pendingConfirmCount ??
    confirmationData.filter((item) => item.required && !item.answer).length
  const readinessQuery = useScopeReadiness(project.id, !demoMode)
  const scopeReady = Boolean(readinessQuery.data?.ready)
  const scopeGateMessage =
    readinessQuery.data?.blockers[0]?.message ??
    '请先在右上角完成「发起逻辑审查」并补齐共创工时后，再生成页面原型'

  const showClarifyGate =
    !demoMode &&
    pendingConfirmCount > 0 &&
    includedRequirements.length === 0 &&
    !bypassClarifyGate

  const closureSession = useScopeClosureReview({
    project,
    hasQuestions: confirmationData.length > 0,
    onLocateRequirement: setSelectedId,
    onContinueToPrototype: () => navigate(projectHref(project.id, 'proto')),
  })

  if (showClarifyGate) {
    return (
      <ScopeClarifyGate
        pendingConfirmCount={pendingConfirmCount}
        confirmationData={confirmationData}
        onBypassClarifyGate={() => setBypassClarifyGate(true)}
      />
    )
  }

  // 功能清单：单行工具条 + 分组表格，零嵌套 TabList。
  return (
    <VStack gap={3} height="100%" style={{ minHeight: 0 }}>
      <ScopeFeaturesToolbar
        category={category}
        onCategoryChange={onCategoryChange}
        featureCount={tree.totals.features}
        flowCount={derived.flowCount}
        ruleCount={derived.ruleCount}
        demoMode={demoMode}
        revisionLocked={project.revision_locked}
        onAddRequirement={onAddRequirement}
        excludedCount={excludedRequirements.length}
        onOpenRecycle={() => setRecycleOpen(true)}
        closureSession={closureSession}
      />
      <Divider />
      <VStack
        gap={3}
        padding={3}
        isScrollable
        style={{ flex: 1, minHeight: 0 }}
      >
        {!demoMode && pendingConfirmCount > 0 && (
          <Banner
            status="info"
            title={`当前仍有 ${pendingConfirmCount} 项关键业务口径待确认`}
            description="请在左侧 AI 提问卡中逐项完成澄清，确认后将生成功能清单，待您完善逻辑后即可手动发起审查。"
          />
        )}
        {!demoMode &&
          pendingConfirmCount === 0 &&
          latestRunStatus === 'clarifying' &&
          composer?.sending && (
            <Banner
              status="info"
              title="澄清口径已确认，正在为您生成功能清单初稿…"
              description="生成后请按需补充描述与页面，再主动点击右上角「发起逻辑审查」。"
            />
          )}
        <ScopeExportErrorBanner
          exportError={exportError}
          onExportErrorChange={onExportErrorChange}
        />
        {category === 'hours' && !demoMode ? (
          <HoursView project={project} />
        ) : category === 'flows' ? (
          <FlowListPanel
            flows={flows.flows}
            flowsPending={flows.isPending}
            flowsError={flows.isError ? flows.errorMessage : null}
            savingFlow={flows.saving}
            projectMatchKeywords={derived.projectMatchKeywords}
            sending={demoMode ? false : (composer?.sending ?? false)}
            locked={project.revision_locked}
            onConfirmFlow={(flowId) => void flows.confirmFlow(flowId)}
            onDeleteFlow={(flowId) => void flows.deleteFlow(flowId)}
            onCreateFlow={flows.createFlow}
            onFillPrompt={(snippet) => {
              if (!demoMode) composer?.fillPromptIntoComposer(snippet)
            }}
            onSubmitPrompt={(text) => {
              if (!demoMode) void composer?.submit(text)
            }}
            flowTitle={viewState.flowTitle}
            onFlowTitleChange={viewState.setFlowTitle}
            flowSteps={viewState.flowSteps}
            onFlowStepsChange={viewState.setFlowSteps}
            flowExceptions={viewState.flowExceptions}
            onFlowExceptionsChange={viewState.setFlowExceptions}
            readOnly={demoMode}
          />
        ) : category === 'rules' ? (
          <RuleListPanel
            customRules={custom.customRules}
            mountedProjectRules={derived.mountedProjectRules}
            ruleCount={derived.ruleCount}
            projectMatchKeywords={derived.projectMatchKeywords}
            sending={demoMode ? false : (composer?.sending ?? false)}
            locked={project.revision_locked}
            onRemoveCustomRule={custom.removeCustomRule}
            onSaveCustomRule={custom.saveCustomRule}
            onSubmitRule={custom.submitCustomRule}
            onFillPrompt={(snippet) => {
              if (!demoMode) composer?.fillPromptIntoComposer(snippet)
            }}
            ruleName={viewState.ruleName}
            onRuleNameChange={viewState.setRuleName}
            ruleStatement={viewState.ruleStatement}
            onRuleStatementChange={viewState.setRuleStatement}
            readOnly={demoMode}
          />
        ) : (
          <ScopeTreePanel
            nodes={tree.nodes}
            totals={tree.totals}
            locked={project.revision_locked}
            onOpenRequirement={(id) => {
              if (!demoMode) setSelectedId(id)
            }}
            requirementActions={demoMode ? undefined : requirementActions}
            onAddGreenfield={demoMode ? undefined : onAddRequirement}
            hideOrigin={demoMode}
            demoMode={demoMode}
            emptyState={demoMode ? undefined : emptyState}
            corrections={{
              onChangePageChannel: tree.actions.setPageChannel,
              onChangeFeatureLayer: tree.actions.setFeatureLayer,
              onChangeFeaturePage: tree.actions.setFeaturePage,
              onUpdateRequirement: tree.actions.updateRequirement,
              onBatchUpdateRequirements: tree.actions.batchUpdateRequirements,
              correctingId: tree.correctingId,
              correctionError: tree.correctionError,
            }}
            planning={
              demoMode
                ? undefined
                : {
                    onCreatePage: tree.actions.createPage,
                    onRenameCustomPage: tree.actions.renameCustomPage,
                    onDeleteCustomPage: tree.actions.deleteCustomPage,
                    onTogglePrototypeInclusion:
                      tree.actions.togglePagePrototypeInclusion,
                    onGeneratePrototype: tree.actions.generateProto,
                    onAddRequirementForPage:
                      onAddRequirementForPage ?? (() => undefined),
                    includedPrototypePagesCount: countIncludedPrototypePages(
                      tree.nodes,
                    ),
                    scopeReady,
                    scopeGateMessage,
                  }
            }
            review={
              demoMode || !review
                ? undefined
                : {
                    pendingCount: review.pendingCandidates.length,
                    approvingAll: review.approvingAll,
                    reviewingId: review.reviewingId,
                    onApproveAll: review.onApproveAll,
                    onReview: review.onReview,
                    onDirectApprove: review.directApprove,
                    onSupplement: review.onSupplement,
                  }
            }
          />
        )}
      </VStack>
      {!demoMode && (
        <RequirementDetailDrawer
          projectId={project.id}
          requirement={selectedRequirement}
          isLocked={project.revision_locked}
          onClose={() => setSelectedId(null)}
          onSaved={async (name) => {
            await queryClient.invalidateQueries({
              queryKey: projectKey(project.id),
            })
            onNoticeChange(`已保存需求「${name}」。`)
          }}
        />
      )}
      <RecycleDrawer
        project={project}
        excludedRequirements={excludedRequirements}
        isOpen={recycleOpen}
        onOpenChange={setRecycleOpen}
        onRestored={onNoticeChange}
      />
    </VStack>
  )
}
