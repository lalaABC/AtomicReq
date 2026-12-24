import { Card, Grid, type TableColumn, VStack } from '@astryxdesign/core'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { AssistDetailTab } from './AssistDetailTab'
import { EstimateDetailTab } from './EstimateDetailTab'
import { ReviewQueuePanel } from './ReviewQueuePanel'
import { ReviewSummaryBar } from './ReviewSummaryBar'
import { reviewStyles } from './styles'
import type {
  DetailSubTab,
  ExtendedCandidateItem,
  SolutionFeatureRow,
} from './types'
import type { CandidateReviewMutations } from './useCandidateReviewMutations'
import type { CandidateReviewState } from './useCandidateReviewState'

export function ReviewWorkbench({
  state,
  mutations,
  activeItem,
  solutionFeatureColumns,
}: {
  state: CandidateReviewState
  mutations: CandidateReviewMutations
  activeItem: ExtendedCandidateItem
  solutionFeatureColumns: TableColumn<SolutionFeatureRow>[]
}) {
  const {
    pendingItems,
    setActiveId,
    detailTab,
    setDetailTab,
    activePromotionType,
    activeDraft,
    activePromotionMeta,
    acceptanceList,
    activeActions,
    reuseFactor,
    roiSummary,
    roleEstimate,
    statementDraft,
    solutionRows,
    showSolutionTable,
    setSolutionRows,
    setStatementDraft,
    updateRoleValue,
    syncSolutionRowHoursToEstimate,
    openReclassifyDialog,
    aiAssistPrompt,
    setAiAssistPrompt,
    aiAssistReply,
    aiTweakPrompt,
    setAiTweakPrompt,
    aiTweakReply,
  } = state
  const {
    patchMutation,
    acceptMutation,
    rejectMutation,
    aiAssistMutation,
    aiTweakMutation,
    handleReuseFactorSwitch,
    handleSaveRoleEstimate,
  } = mutations

  return (
    <Grid gap={3} xstyle={reviewStyles.workbenchGrid}>
      {/* 左栏：待审队列紧凑可滚动目录 */}
      <ReviewQueuePanel
        pendingItems={pendingItems}
        activeItem={activeItem}
        onSelect={setActiveId}
      />

      {/* 右栏：聚焦审阅台 */}
      <Card padding={4}>
        <VStack gap={3}>
          {/* 顶部 1 条紧凑「AI 归类与 ROI 摘要条」 */}
          <ReviewSummaryBar
            activeItem={activeItem}
            activeDraft={activeDraft}
            activePromotionMeta={activePromotionMeta}
            activePromotionType={activePromotionType}
            activeActions={activeActions}
            reuseFactor={reuseFactor}
            roiSummary={roiSummary}
            isPatchPending={patchMutation.isPending}
            isRejectPending={rejectMutation.isPending}
            isAcceptPending={acceptMutation.isPending}
            openReclassifyDialog={openReclassifyDialog}
            onReject={(vars) => rejectMutation.mutate(vars)}
            onAccept={(item) => acceptMutation.mutate(item)}
            handleReuseFactorSwitch={handleReuseFactorSwitch}
          />

          {/* 中间 2 个清爽子页签 */}
          <TabList
            value={detailTab}
            onChange={(value) => setDetailTab(value as DetailSubTab)}
            size="sm"
            isFullBleed
          >
            <Tab value="estimate" label="清单与工时核定" />
            <Tab value="assist" label="AI 辅助微调与原文依据" />
          </TabList>

          {detailTab === 'estimate' ? (
            <EstimateDetailTab
              roleEstimate={roleEstimate}
              reuseFactor={reuseFactor}
              isPatchPending={patchMutation.isPending}
              handleSaveRoleEstimate={handleSaveRoleEstimate}
              updateRoleValue={updateRoleValue}
              showSolutionTable={showSolutionTable}
              solutionRows={solutionRows}
              solutionFeatureColumns={solutionFeatureColumns}
              setSolutionRows={setSolutionRows}
              syncSolutionRowHoursToEstimate={syncSolutionRowHoursToEstimate}
              statementDraft={statementDraft}
              setStatementDraft={setStatementDraft}
              acceptanceList={acceptanceList}
            />
          ) : (
            <AssistDetailTab
              activeItem={activeItem}
              activeDraft={activeDraft}
              activePromotionMeta={activePromotionMeta}
              aiAssistPrompt={aiAssistPrompt}
              setAiAssistPrompt={setAiAssistPrompt}
              aiAssistReply={aiAssistReply}
              isAiAssistPending={aiAssistMutation.isPending}
              onAiAssist={() => aiAssistMutation.mutate()}
              aiTweakPrompt={aiTweakPrompt}
              setAiTweakPrompt={setAiTweakPrompt}
              aiTweakReply={aiTweakReply}
              isAiTweakPending={aiTweakMutation.isPending}
              onAiTweak={() => aiTweakMutation.mutate()}
            />
          )}
        </VStack>
      </Card>
    </Grid>
  )
}
