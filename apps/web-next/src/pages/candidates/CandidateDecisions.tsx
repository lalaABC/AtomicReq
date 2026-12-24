import {
  Button,
  Heading,
  HStack,
  Table,
  type TableColumn,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import {
  type CandidateReviewItem,
  listCandidateDecisions,
} from '../../api/client'
import {
  candidateName,
  DecisionInspector,
  decisionLabel,
} from './DecisionInspector'

const PAGE_SIZE = 20
export function CandidateDecisions({ userId }: { userId: string }) {
  const [offset, setOffset] = useState(0)
  const [selected, setSelected] = useState<string | null>(null)
  const list = useQuery({
    queryKey: ['candidate-decisions', userId, offset],
    queryFn: () => listCandidateDecisions(offset, PAGE_SIZE),
    refetchOnMount: 'always',
  })
  const columns: TableColumn<CandidateReviewItem>[] = [
    {
      key: 'name',
      header: '候选资产',
      renderCell: (item) => <Text type="body">{candidateName(item)}</Text>,
    },
    {
      key: 'result',
      header: '当前裁决',
      renderCell: (item) => (
        <Text type="body">{decisionLabel(item.review_status)}</Text>
      ),
    },
    {
      key: 'open',
      header: '历史与草稿',
      renderCell: (item) => (
        <Button
          label="查看裁决"
          size="sm"
          onClick={() => setSelected(item.id)}
        />
      ),
    },
  ]
  if (selected)
    return (
      <DecisionInspector
        key={selected}
        id={selected}
        userId={userId}
        onBack={() => setSelected(null)}
      />
    )
  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center">
        <Heading level={3} weight="semibold">
          已裁决记录
        </Heading>
        <Button
          size="sm"
          label="刷新记录"
          isLoading={list.isFetching}
          onClick={() => void list.refetch()}
        />
      </HStack>
      {list.isError ? (
        <Banner
          status="error"
          title="裁决记录读取失败"
          description={list.error.message}
        />
      ) : !list.data ? (
        <Text type="supporting">正在读取记录…</Text>
      ) : list.data.items.length ? (
        <Table idKey="id" data={list.data.items} columns={columns} />
      ) : (
        <Text type="supporting">暂无已裁决候选</Text>
      )}
      {list.data && (offset > 0 || list.data.total > PAGE_SIZE) && (
        <HStack gap={2}>
          <Button
            label="上一页"
            isDisabled={!offset}
            onClick={() => setOffset(offset - PAGE_SIZE)}
          />
          <Button
            label="下一页"
            isDisabled={offset + PAGE_SIZE >= list.data.total}
            onClick={() => setOffset(offset + PAGE_SIZE)}
          />
        </HStack>
      )}
    </VStack>
  )
}
