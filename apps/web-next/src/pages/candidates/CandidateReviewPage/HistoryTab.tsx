import {
  Card,
  HStack,
  Spinner,
  Table,
  type TableColumn,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { useTableResize } from '../../../shared/ui'
import type { ExtendedCandidateItem } from './types'

export function HistoryTab({
  isPending,
  isError,
  error,
  historyItems,
  historyColumns,
}: {
  isPending: boolean
  isError: boolean
  error: unknown
  historyItems: ExtendedCandidateItem[]
  historyColumns: TableColumn<ExtendedCandidateItem>[]
}) {
  const { columnResize } = useTableResize('candidate_history', historyColumns)

  return (
    <Card padding={0}>
      {isPending ? (
        <HStack hAlign="center" padding={10}>
          <Spinner label="正在读取审核历史流水…" />
        </HStack>
      ) : isError ? (
        <Banner
          status="error"
          title="审核历史流水读取失败"
          description={error instanceof Error ? error.message : '请稍后重试'}
        />
      ) : historyItems.length ? (
        <Table
          data={historyItems}
          columns={historyColumns}
          idKey="id"
          density="compact"
          hasHover
          plugins={{ columnResize }}
        />
      ) : (
        <EmptyState
          title="暂无审核历史流水"
          description="在「待审队列」批准或忽略归档后自动留痕"
        />
      )}
    </Card>
  )
}
