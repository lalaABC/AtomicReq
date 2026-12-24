import {
  Button,
  Card,
  Heading,
  HStack,
  Icon,
  Layout,
  LayoutContent,
  LayoutHeader,
  Pagination,
  Table,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { IconButton } from '@astryxdesign/core/IconButton'
import { Spinner } from '@astryxdesign/core/Spinner'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { ArrowPathIcon, MagnifyingGlassIcon } from '@heroicons/react/24/outline'
import { useMemo, useRef, useState } from 'react'
import type { ProjectListItem, UserInfo } from '../../api/client'
import {
  canEditProject,
  needsDepartmentAssignment,
} from '../../auth/permissions'
import { useTableResize } from '../../shared/ui'
import { navigate, projectHref, projectsHref } from '../../shell/router'
import { ProjectArchiveDialog } from './ProjectArchiveDialog'
import { ProjectMembersDialog } from './ProjectMembersDialog'
import { stageCountForFilter } from './projectMeta'
import { makeColumns, makeReviewQueueColumns } from './projectsPageColumns'
import {
  PAGE_SIZE_OPTIONS,
  STAGE_TABS,
  type StageFilter,
} from './projectsPageModel'
import { useProjectArchiveDialog } from './useProjectArchiveDialog'
import { useProjectListQuery } from './useProjectListQuery'
import { useProjectMembersDialog } from './useProjectMembersDialog'

type Props = {
  canCreate: boolean
  initialQuery?: string
  initialStage?: string
  reviewQueueMode?: boolean
  user?: UserInfo
}

export function ProjectsPage({
  initialQuery = '',
  initialStage,
  reviewQueueMode = false,
  canCreate,
  user,
}: Props) {
  const {
    stageFilter,
    setStageFilter,
    keyword,
    setKeyword,
    page,
    setPage,
    pageSize,
    setPageSize,
    projects,
    clearFilters,
  } = useProjectListQuery(initialQuery, initialStage, reviewQueueMode)
  const allowEdit = user ? canEditProject(user) : canCreate
  const missingDept = needsDepartmentAssignment(user)
  const [notice, setNotice] = useState<string | null>(null)
  const openCreateDialog = () => navigate(projectsHref())
  const membersState = useProjectMembersDialog(setNotice)
  const archiveState = useProjectArchiveDialog(setNotice)

  const items = projects.data?.items ?? []
  const total = projects.data?.total ?? 0
  const counts = projects.data?.counts ?? {}
  const activeCount = counts.active ?? 0
  const grandTotal = counts.total ?? 0

  const actionHandlersRef = useRef({
    openMembers: (project: ProjectListItem) => {
      membersState.setMemberError(null)
      membersState.setSelectedCandidateId('')
      membersState.setMemberProject(project)
    },
    openArchive: (project: ProjectListItem) => {
      archiveState.archiveMutation.reset()
      archiveState.setArchiveTarget(project)
    },
  })
  actionHandlersRef.current = {
    openMembers: (project) => {
      membersState.setMemberError(null)
      membersState.setSelectedCandidateId('')
      membersState.setMemberProject(project)
    },
    openArchive: (project) => {
      archiveState.archiveMutation.reset()
      archiveState.setArchiveTarget(project)
    },
  }

  const columns = useMemo(
    () =>
      reviewQueueMode
        ? makeReviewQueueColumns((projectId, tab) =>
            navigate(projectHref(projectId, tab)),
          )
        : makeColumns(
            (projectId, tab) => navigate(projectHref(projectId, tab)),
            (project) => actionHandlersRef.current.openMembers(project),
            (project) => actionHandlersRef.current.openArchive(project),
            allowEdit,
          ),
    [allowEdit, reviewQueueMode],
  )
  const { columnResize, resetWidths, hasCustomWidths } = useTableResize(
    reviewQueueMode ? 'project_review_queue' : 'projects_list',
    columns,
  )

  return (
    <>
      <Layout
        height="fill"
        header={
          <LayoutHeader hasDivider padding={4}>
            <VStack gap={3}>
              <HStack vAlign="center" hAlign="between" wrap="wrap" gap={3}>
                <VStack gap={1}>
                  <Heading level={2}>
                    {reviewQueueMode ? '项目待审' : '全部项目'}
                  </Heading>
                  <Text type="supporting">
                    {reviewQueueMode
                      ? `${user?.department ? `所属部门：${user.department} · ` : ''}共 ${projects.data ? total : '…'} 个待审核项目`
                      : `共 ${projects.data ? activeCount : '…'} 个活跃项目`}
                  </Text>
                </VStack>
                {canCreate && !reviewQueueMode && (
                  <Button
                    size="sm"
                    variant="primary"
                    label="AI 新建"
                    onClick={openCreateDialog}
                  />
                )}
              </HStack>

              {!reviewQueueMode && (
                <TabList
                  value={stageFilter}
                  onChange={(value) => {
                    setStageFilter(value as StageFilter)
                    setPage(1)
                  }}
                  size="sm"
                >
                  {STAGE_TABS.map((tab) => (
                    <Tab
                      key={tab.value}
                      value={tab.value}
                      label={tab.label}
                      endContent={
                        <Text type="supporting">
                          {projects.data
                            ? stageCountForFilter(counts, tab.value)
                            : '…'}
                        </Text>
                      }
                    />
                  ))}
                </TabList>
              )}
            </VStack>
          </LayoutHeader>
        }
        content={
          <LayoutContent padding={4}>
            <VStack gap={3}>
              {missingDept && (
                <Banner
                  status="warning"
                  title="尚未分配所属部门"
                  description="当前账号只能查看所属部门的项目，请联系管理员在「成员与权限」中设置所属部门。"
                />
              )}
              {notice && (
                <Banner
                  status="success"
                  title={notice}
                  onDismiss={() => setNotice(null)}
                />
              )}

              <HStack vAlign="center" hAlign="between" wrap="wrap" gap={2}>
                <HStack gap={2} vAlign="center" wrap="wrap">
                  <TextInput
                    label="筛选当前列表"
                    isLabelHidden
                    size="sm"
                    value={keyword}
                    onChange={setKeyword}
                    placeholder="按编号、项目名或行业筛选…"
                    startIcon={MagnifyingGlassIcon}
                    hasClear
                    width={260}
                  />
                  {projects.data && (
                    <Text type="supporting" hasTabularNumbers>
                      当前范围共 {total} 个项目
                    </Text>
                  )}
                </HStack>

                <HStack gap={1} vAlign="center">
                  {hasCustomWidths && (
                    <Button
                      size="sm"
                      variant="ghost"
                      label="重置列宽"
                      onClick={resetWidths}
                    />
                  )}
                  <IconButton
                    label={
                      projects.isFetching ? '正在刷新项目列表' : '刷新项目列表'
                    }
                    tooltip="刷新项目列表"
                    variant="ghost"
                    size="sm"
                    icon={<Icon icon={ArrowPathIcon} size="sm" />}
                    isLoading={projects.isFetching}
                    onClick={() => void projects.refetch()}
                  />
                </HStack>
              </HStack>

              {projects.isPending ? (
                <HStack hAlign="center" padding={10}>
                  <Spinner label="正在读取项目列表…" />
                </HStack>
              ) : projects.isError ? (
                <Banner
                  status="error"
                  title="项目列表读取失败"
                  description={
                    projects.error instanceof Error
                      ? projects.error.message
                      : '请稍后重试'
                  }
                  endContent={
                    <Button
                      label="重新加载"
                      variant="secondary"
                      size="sm"
                      onClick={() => void projects.refetch()}
                    />
                  }
                />
              ) : items.length === 0 ? (
                <Card padding={4}>
                  {reviewQueueMode ? (
                    <EmptyState
                      title="暂无待审核项目"
                      description="本部门成员提交定稿送审后，待核定项目会自动出现在此列表。"
                      actions={
                        <Button
                          label="刷新列表"
                          variant="secondary"
                          onClick={() => void projects.refetch()}
                        />
                      }
                    />
                  ) : grandTotal === 0 ? (
                    <EmptyState
                      title="还没有项目"
                      description={
                        canCreate
                          ? '在首页 AI 输入框描述客户需求即可起盘，也可以直接 AI 新建。'
                          : '当前可见范围内暂无项目。'
                      }
                      actions={
                        <HStack gap={2}>
                          {canCreate && (
                            <Button
                              label="AI 新建"
                              variant="primary"
                              onClick={openCreateDialog}
                            />
                          )}
                          <Button
                            label="重新加载"
                            variant="secondary"
                            onClick={() => void projects.refetch()}
                          />
                        </HStack>
                      }
                    />
                  ) : (
                    <EmptyState
                      title="没有匹配的项目"
                      description="清空筛选后可查看全部项目。"
                      actions={
                        <Button
                          label="清空筛选"
                          variant="secondary"
                          onClick={clearFilters}
                        />
                      }
                    />
                  )}
                </Card>
              ) : (
                <VStack gap={2}>
                  <Card padding={0}>
                    <Table
                      data={items}
                      columns={columns}
                      idKey="id"
                      density="compact"
                      hasHover
                      textOverflow="truncate"
                      plugins={{ columnResize }}
                      rowIndexStart={(page - 1) * pageSize + 1}
                      rowCount={total}
                    />
                  </Card>
                  <HStack vAlign="center" hAlign="between" wrap="wrap" gap={2}>
                    <Text type="supporting">当前范围共 {total} 个项目</Text>
                    <Pagination
                      page={page}
                      onChange={setPage}
                      totalItems={total}
                      pageSize={pageSize}
                      pageSizeOptions={PAGE_SIZE_OPTIONS}
                      onPageSizeChange={(size) => {
                        setPageSize(size)
                        setPage(1)
                      }}
                      size="sm"
                    />
                  </HStack>
                </VStack>
              )}
            </VStack>
          </LayoutContent>
        }
      />

      <ProjectMembersDialog
        state={membersState}
        onClose={() => {
          membersState.setMemberProject(null)
          membersState.setMemberError(null)
        }}
      />

      <ProjectArchiveDialog
        state={archiveState}
        onClose={() => {
          archiveState.setArchiveTarget(null)
          archiveState.archiveMutation.reset()
        }}
      />
    </>
  )
}
