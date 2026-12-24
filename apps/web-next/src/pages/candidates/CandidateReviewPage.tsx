import {
  Button,
  Card,
  Heading,
  HStack,
  Layout,
  LayoutContent,
  LayoutHeader,
  Spinner,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { CandidateDecisions } from './CandidateDecisions'
import { HistoryTab } from './CandidateReviewPage/HistoryTab'
import { buildHistoryColumns } from './CandidateReviewPage/historyColumns'
import { NewDraftDialog } from './CandidateReviewPage/NewDraftDialog'
import { ReclassifyDialog } from './CandidateReviewPage/ReclassifyDialog'
import { ReviewWorkbench } from './CandidateReviewPage/ReviewWorkbench'
import { buildSolutionFeatureColumns } from './CandidateReviewPage/solutionFeatureColumns'
import type { ActiveTab } from './CandidateReviewPage/types'
import { useCandidateReviewMutations } from './CandidateReviewPage/useCandidateReviewMutations'
import { useCandidateReviewState } from './CandidateReviewPage/useCandidateReviewState'

export function CandidateReviewPage({ userId }: { userId: string }) {
  const state = useCandidateReviewState(userId)
  const mutations = useCandidateReviewMutations(state)
  const {
    activeTab,
    setActiveTab,
    note,
    setNote,
    newDraftOpen,
    setNewDraftOpen,
    rawText,
    setRawText,
    reclassifyOpen,
    setReclassifyOpen,
    editPromotionType,
    setEditPromotionType,
    editCode,
    setEditCode,
    editName,
    setEditName,
    editModulePath,
    setEditModulePath,
    editDomain,
    setEditDomain,
    pendingQuery,
    allQuery,
    pendingItems,
    historyItems,
    activeItem,
    solutionRows,
    setSolutionRows,
    syncSolutionRowHoursToEstimate,
    reuseFactor,
  } = state
  const { patchMutation, draftMutation, handleSaveReclassify } = mutations
  const solutionFeatureColumns = buildSolutionFeatureColumns({
    solutionRows,
    setSolutionRows,
    syncSolutionRowHoursToEstimate,
    reuseFactor,
  })
  const historyColumns = buildHistoryColumns()

  return (
    <Layout height="fill">
      <LayoutHeader hasDivider>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={3}>
          <HStack gap={4} vAlign="center" wrap="wrap">
            <Heading level={2}>入库待审</Heading>
            <TabList
              value={activeTab}
              onChange={(value) => setActiveTab(value as ActiveTab)}
              size="sm"
            >
              <Tab
                value="pending"
                label="待审队列"
                endContent={
                  <Text type="supporting" hasTabularNumbers>
                    {pendingItems.length}
                  </Text>
                }
              />
              <Tab
                value="history"
                label="审核历史流水"
                endContent={
                  <Text type="supporting" hasTabularNumbers>
                    {historyItems.length}
                  </Text>
                }
              />
              <Tab value="decisions" label="已裁决记录与更正" />
            </TabList>
          </HStack>

          <Button
            label="+ 粘贴需求生成草案"
            size="sm"
            variant="secondary"
            onClick={() => setNewDraftOpen(true)}
          />
        </HStack>
      </LayoutHeader>
      <LayoutContent padding={4}>
        <VStack gap={3}>
          {note && (
            <Banner
              status="info"
              title="审核提示"
              description={note}
              onDismiss={() => setNote(null)}
            />
          )}

          {activeTab === 'pending' ? (
            pendingQuery.isPending ? (
              <Card padding={4}>
                <HStack hAlign="center" padding={6}>
                  <Spinner label="正在读取待审队列…" />
                </HStack>
              </Card>
            ) : pendingQuery.isError ? (
              <Banner
                status="error"
                title="待审队列读取失败"
                description={
                  pendingQuery.error instanceof Error
                    ? pendingQuery.error.message
                    : '请稍后重试'
                }
              />
            ) : !activeItem ? (
              <Card padding={4}>
                <EmptyState
                  title="当前待审队列已全部清空"
                  description="从右上角生成草案，或切到审核历史流水"
                  actions={
                    <Button
                      label="+ 粘贴需求生成草案"
                      variant="primary"
                      onClick={() => setNewDraftOpen(true)}
                    />
                  }
                />
              </Card>
            ) : (
              /* 左右分栏工作台：左栏待审队列目录 + 右栏聚焦审阅台 */
              <ReviewWorkbench
                state={state}
                mutations={mutations}
                activeItem={activeItem}
                solutionFeatureColumns={solutionFeatureColumns}
              />
            )
          ) : activeTab === 'history' ? (
            <HistoryTab
              isPending={allQuery.isPending}
              isError={allQuery.isError}
              error={allQuery.error}
              historyItems={historyItems}
              historyColumns={historyColumns}
            />
          ) : (
            <CandidateDecisions userId={userId} />
          )}
        </VStack>
      </LayoutContent>

      {/* 粘贴需求生成草案弹窗 */}
      <NewDraftDialog
        newDraftOpen={newDraftOpen}
        setNewDraftOpen={setNewDraftOpen}
        rawText={rawText}
        setRawText={setRawText}
        isDraftPending={draftMutation.isPending}
        onCreateDraft={(text) => draftMutation.mutate(text)}
      />

      {/* 改类型 / 归属弹窗 */}
      <ReclassifyDialog
        reclassifyOpen={reclassifyOpen}
        setReclassifyOpen={setReclassifyOpen}
        editPromotionType={editPromotionType}
        setEditPromotionType={setEditPromotionType}
        editCode={editCode}
        setEditCode={setEditCode}
        editName={editName}
        setEditName={setEditName}
        editModulePath={editModulePath}
        setEditModulePath={setEditModulePath}
        editDomain={editDomain}
        setEditDomain={setEditDomain}
        isPatchPending={patchMutation.isPending}
        handleSaveReclassify={handleSaveReclassify}
      />
    </Layout>
  )
}
