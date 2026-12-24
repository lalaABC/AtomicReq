import {
  HStack,
  Layout,
  LayoutContent,
  StackItem,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { useState } from 'react'
import type { UserInfo } from '../../api/client'
import {
  canApproveProjectReview,
  canCreateProject,
  canReviewPromotions,
  needsDepartmentAssignment,
} from '../../auth/permissions'
import { HomeKpiGrid } from './HomeKpiGrid'
import { HomeTodoCard } from './HomeTodoCard'
import { HomeTopSection } from './HomeTopSection'
import type { RecentFilter } from './homeHelpers'
import { RecentProjectsSection } from './RecentProjectsSection'
import { useHomeOverview } from './useHomeOverview'

type Props = {
  user: UserInfo
}

export function HomePage({ user }: Props) {
  const { id: userId, display_name: displayName } = user
  const [recentFilter, setRecentFilter] = useState<RecentFilter>('all')

  const allowCreate = canCreateProject(user)
  const allowReviewCandidates = canReviewPromotions(user)
  const allowApproveReview = canApproveProjectReview(user)
  const missingDept = needsDepartmentAssignment(user)
  const isReviewerFocus = allowApproveReview && !allowCreate

  const {
    projects,
    candidates,
    questionSummary,
    pendingCandidates,
    pendingReviewProjects,
    pendingReviewTotal,
    focusRows,
    filteredRecentPool,
    confirmProject,
    activeCount,
  } = useHomeOverview({
    userId,
    allowCreate,
    allowReviewCandidates,
    recentFilter,
  })

  const projectsColumn = (
    <RecentProjectsSection
      recentFilter={recentFilter}
      onRecentFilterChange={setRecentFilter}
      filteredRecentPool={filteredRecentPool}
      focusRows={focusRows}
      projects={projects}
      allowCreate={allowCreate}
      flexWeight={isReviewerFocus ? 1.15 : 1.85}
    />
  )

  const todoColumn = (
    <StackItem
      size="fill"
      style={{
        flex: isReviewerFocus ? '1.35 1 24rem' : '1 1 20rem',
        minWidth: 'min(100%, 20rem)',
      }}
    >
      <HomeTodoCard
        pendingReviewProjects={pendingReviewProjects}
        allowApproveReview={allowApproveReview}
        confirmProject={confirmProject}
        questionSummary={questionSummary}
        allowReviewCandidates={allowReviewCandidates}
        pendingCandidates={pendingCandidates}
      />
    </StackItem>
  )

  return (
    <Layout>
      <LayoutContent padding={5}>
        <VStack
          gap={4}
          width="100%"
          maxWidth="80rem"
          style={{ marginInline: 'auto', minWidth: 0 }}
        >
          {missingDept && (
            <Banner
              status="warning"
              title="尚未分配所属部门"
              description="当前账号按部门范围查看和审核项目，请联系管理员在「成员与权限」中设置所属部门。"
            />
          )}

          <HomeTopSection displayName={displayName} allowCreate={allowCreate} />

          <HomeKpiGrid
            projectsPending={projects.isPending}
            activeCount={activeCount}
            questionSummary={questionSummary}
            confirmProjectId={confirmProject?.id}
            allowApproveReview={allowApproveReview}
            pendingReviewTotal={pendingReviewTotal}
            allowReviewCandidates={allowReviewCandidates}
            candidatesPending={candidates.isPending}
            pendingCandidates={pendingCandidates}
          />

          <HStack gap={4} vAlign="start" wrap="wrap">
            {isReviewerFocus ? (
              <>
                {todoColumn}
                {projectsColumn}
              </>
            ) : (
              <>
                {projectsColumn}
                {todoColumn}
              </>
            )}
          </HStack>
        </VStack>
      </LayoutContent>
    </Layout>
  )
}
