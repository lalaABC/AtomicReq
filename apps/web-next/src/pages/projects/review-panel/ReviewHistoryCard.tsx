import {
  Heading,
  HStack,
  Table,
  type TableColumn,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import type { UseQueryResult } from '@tanstack/react-query'
import type { Review } from './types'

export function ReviewHistoryCard({
  history,
  historyColumns,
}: {
  history: UseQueryResult<Review[]>
  historyColumns: TableColumn<Review>[]
}) {
  return (
    <VStack gap={4}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Heading level={3}>评审与修订历史</Heading>
          <Text type="supporting" hasTabularNumbers>
            共 {history.data?.length ?? 0} 条
          </Text>
        </HStack>
        {history.isPending && <Text type="body">正在读取评审记录…</Text>}
        {history.isError && (
          <Banner
            status="error"
            title="评审读取失败"
            description={history.error.message}
          />
        )}
        {history.isSuccess && !history.data.length && (
          <Text type="supporting">暂无评审记录，通过门禁后可送审。</Text>
        )}
        {history.isSuccess && history.data.length > 0 && (
          <VStack gap={0}>
            <Table<Review>
              data={history.data}
              columns={historyColumns}
              idKey="id"
              density="compact"
              hasHover
              textOverflow="wrap"
            />
          </VStack>
        )}
      </VStack>
    </VStack>
  )
}
