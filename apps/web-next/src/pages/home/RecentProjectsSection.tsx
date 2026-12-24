import {
  Card,
  HStack,
  Link,
  Spinner,
  StackItem,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Tab, TabList } from '@astryxdesign/core/TabList'
import { Table } from '@astryxdesign/core/Table'
import { useMemo } from 'react'
import type { ProjectListItem } from '../../api/client'
import { useTableResize } from '../../shared/ui'
import { allProjectsHref } from '../../shell/router'
import {
  isActiveCommStage,
  isReviewStage,
  projectColumns,
  type RecentFilter,
} from './homeHelpers'

export function RecentProjectsSection({
  recentFilter,
  onRecentFilterChange,
  filteredRecentPool,
  focusRows,
  projects,
  allowCreate,
  flexWeight = 1.85,
}: {
  recentFilter: RecentFilter
  onRecentFilterChange: (value: RecentFilter) => void
  filteredRecentPool: ProjectListItem[]
  focusRows: ProjectListItem[]
  projects: {
    isPending: boolean
    isError: boolean
    error: unknown
  }
  allowCreate: boolean
  flexWeight?: number
}) {
  const columns = useMemo(() => projectColumns(), [])
  const { columnResize } = useTableResize('home_recent_projects', columns)

  return (
    <StackItem
      size="fill"
      style={{
        flex: `${flexWeight} 1 32rem`,
        minWidth: 'min(100%, 32rem)',
      }}
    >
      <VStack gap={3} width="100%" style={{ minWidth: 0 }}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="body" weight="semibold">
              继续推进的项目
            </Text>
            <TabList
              value={recentFilter}
              onChange={(val) => onRecentFilterChange(val as RecentFilter)}
              size="sm"
            >
              <Tab value="all" label={`全部 ${focusRows.length}`} />
              <Tab
                value="active_comm"
                label={`沟通与评估 ${focusRows.filter((r) => isActiveCommStage(r.stage)).length}`}
              />
              <Tab
                value="review_locked"
                label={`待审与定稿 ${focusRows.filter((r) => isReviewStage(r.stage) || r.stage === 'approved').length}`}
              />
            </TabList>
          </HStack>
          <Link href={allProjectsHref()} isStandalone>
            全部项目
          </Link>
        </HStack>

        {projects.isPending ? (
          <Card padding={4}>
            <HStack hAlign="center" padding={4}>
              <Spinner label="正在读取项目…" />
            </HStack>
          </Card>
        ) : projects.isError ? (
          <Banner
            status="error"
            title="项目读取失败"
            description={
              projects.error instanceof Error
                ? projects.error.message
                : '请稍后重试'
            }
          />
        ) : filteredRecentPool.length === 0 ? (
          <Card padding={4}>
            <EmptyState
              title={
                recentFilter === 'all' ? '还没有项目' : '当前筛选下暂无项目'
              }
              description={
                recentFilter === 'all'
                  ? allowCreate
                    ? '在上方 AI 输入框描述客户需求即可起盘。'
                    : '当前可见范围内暂无项目。'
                  : '切换到「全部」查看更多项目。'
              }
            />
          </Card>
        ) : (
          <Card padding={0}>
            <Table
              data={filteredRecentPool}
              columns={columns}
              idKey="id"
              density="compact"
              hasHover
              textOverflow="truncate"
              plugins={{ columnResize }}
            />
          </Card>
        )}
      </VStack>
    </StackItem>
  )
}
