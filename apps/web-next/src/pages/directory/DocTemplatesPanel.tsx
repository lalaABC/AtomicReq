import type { TableColumn } from '@astryxdesign/core'
import {
  Button,
  Card,
  HStack,
  Icon,
  Table,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import {
  SegmentedControl,
  SegmentedControlItem,
} from '@astryxdesign/core/SegmentedControl'
import { Spinner } from '@astryxdesign/core/Spinner'
import { pixel, proportional } from '@astryxdesign/core/Table'
import {
  ArrowDownTrayIcon,
  ArrowUpTrayIcon,
  CheckCircleIcon,
  CodeBracketIcon,
  TrashIcon,
} from '@heroicons/react/24/outline'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  type DocTemplateItem,
  type DocTemplateType,
  deleteDocTemplate,
  downloadDocTemplate,
  listDocTemplates,
  setDefaultDocTemplate,
} from '../../api/docTemplates'
import { useTableResize } from '../../shared/ui'
import { DocTemplateUploadDialog } from './DocTemplateUploadDialog'
import { DocTemplateVariablesDialog } from './DocTemplateVariablesDialog'

type FilterType = 'all' | DocTemplateType

function formatFileSize(bytes: number): string {
  if (!bytes) return '—'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`
}

function formatUpdatedAt(iso: string): string {
  if (!iso) return '随版本内置'
  return iso.slice(0, 16).replace('T', ' ')
}

export function DocTemplatesPanel({ isAdmin }: { isAdmin: boolean }) {
  const queryClient = useQueryClient()
  const [filterType, setFilterType] = useState<FilterType>('all')
  const [uploadOpen, setUploadOpen] = useState(false)
  const [varsOpen, setVarsOpen] = useState(false)
  const [feedback, setFeedback] = useState<{
    status: 'success' | 'error'
    message: string
  } | null>(null)

  const listQuery = useQuery({
    queryKey: ['doc-templates'],
    queryFn: () => listDocTemplates(),
  })

  const refresh = () =>
    queryClient.invalidateQueries({ queryKey: ['doc-templates'] })

  const defaultMutation = useMutation({
    mutationFn: (id: string) => setDefaultDocTemplate(id),
    onSuccess: (item) => {
      void refresh()
      setFeedback({
        status: 'success',
        message: `已将「${item.name}」设为${item.doc_type_label}默认模板`,
      })
    },
    onError: (err) => {
      setFeedback({
        status: 'error',
        message: err instanceof Error ? err.message : '设置默认失败',
      })
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deleteDocTemplate(id),
    onSuccess: () => {
      void refresh()
      setFeedback({ status: 'success', message: '模板已删除' })
    },
    onError: (err) => {
      setFeedback({
        status: 'error',
        message: err instanceof Error ? err.message : '删除失败',
      })
    },
  })

  const items = listQuery.data?.items ?? []
  const filteredItems = useMemo(
    () =>
      filterType === 'all'
        ? items
        : items.filter((it) => it.doc_type === filterType),
    [filterType, items],
  )

  const baseColumns: TableColumn<DocTemplateItem>[] = useMemo(
    () => [
      {
        key: 'name',
        header: '模板名称',
        width: proportional(3, { minWidth: 260 }),
        renderCell: (row) => (
          <VStack gap={0}>
            <HStack gap={2} vAlign="center">
              <Text type="body" weight="semibold">
                {row.name}
              </Text>
              {row.is_default && <Token size="sm" label="默认" />}
              {row.builtin && <Token size="sm" label="内置" />}
            </HStack>
            {row.description && (
              <Text type="supporting" maxLines={2}>
                {row.description}
              </Text>
            )}
          </VStack>
        ),
      },
      {
        key: 'doc_type',
        header: '类型',
        width: pixel(130),
        renderCell: (row) => (
          <Text type="supporting">{row.doc_type_label}</Text>
        ),
      },
      {
        key: 'variables',
        header: '占位符',
        width: pixel(88),
        align: 'center',
        renderCell: (row) => (
          <Text type="supporting" hasTabularNumbers>
            {row.variables.length} 个
          </Text>
        ),
      },
      {
        key: 'size',
        header: '大小',
        width: pixel(96),
        align: 'end',
        renderCell: (row) => (
          <Text type="supporting" hasTabularNumbers>
            {formatFileSize(row.size)}
          </Text>
        ),
      },
      {
        key: 'updated_at',
        header: '更新时间',
        width: pixel(148),
        renderCell: (row) => (
          <Text type="supporting" hasTabularNumbers>
            {formatUpdatedAt(row.updated_at)}
          </Text>
        ),
      },
      {
        key: 'actions',
        header: '操作',
        width: pixel(240),
        align: 'end',
        resizable: false,
        renderCell: (row) => (
          <HStack gap={1} hAlign="end" vAlign="center">
            {isAdmin && !row.is_default && (
              <Button
                size="sm"
                variant="ghost"
                label="设为默认"
                icon={<Icon icon={CheckCircleIcon} size="sm" />}
                isDisabled={defaultMutation.isPending}
                onClick={() => defaultMutation.mutate(row.id)}
              />
            )}
            <Button
              size="sm"
              variant="ghost"
              label="下载"
              icon={<Icon icon={ArrowDownTrayIcon} size="sm" />}
              onClick={() => void downloadDocTemplate(row)}
            />
            {isAdmin && !row.builtin && (
              <Button
                size="sm"
                variant="ghost"
                label="删除"
                icon={<Icon icon={TrashIcon} size="sm" />}
                isDisabled={deleteMutation.isPending}
                onClick={() => deleteMutation.mutate(row.id)}
              />
            )}
          </HStack>
        ),
      },
    ],
    [defaultMutation, deleteMutation, isAdmin],
  )

  const { columnResize } = useTableResize('doc_templates', baseColumns)

  return (
    <VStack gap={4}>
      <HStack
        hAlign="between"
        vAlign="center"
        gap={3}
        style={{ flexWrap: 'wrap' }}
      >
        <SegmentedControl
          label="筛选文档类型"
          value={filterType}
          onChange={(value) => setFilterType(value as FilterType)}
          size="sm"
        >
          <SegmentedControlItem value="all" label="全部" />
          <SegmentedControlItem value="srs" label="需求规格说明书" />
          <SegmentedControlItem value="confirmation" label="确认书" />
          <SegmentedControlItem value="contract" label="合同" />
          <SegmentedControlItem value="other" label="其他" />
        </SegmentedControl>

        <HStack gap={2} vAlign="center">
          <Button
            variant="secondary"
            label="占位符说明"
            icon={<Icon icon={CodeBracketIcon} size="sm" />}
            onClick={() => setVarsOpen(true)}
          />
          {isAdmin && (
            <Button
              variant="primary"
              label="上传模板"
              icon={<Icon icon={ArrowUpTrayIcon} size="sm" />}
              onClick={() => setUploadOpen(true)}
            />
          )}
        </HStack>
      </HStack>

      {feedback && (
        <Banner
          status={feedback.status}
          title={feedback.message}
          onDismiss={() => setFeedback(null)}
        />
      )}

      {listQuery.isLoading ? (
        <HStack hAlign="center" padding={6}>
          <Spinner size="md" />
        </HStack>
      ) : listQuery.isError ? (
        <Banner status="error" title="模板列表加载失败，请刷新重试" />
      ) : filteredItems.length === 0 ? (
        <Card padding={4}>
          <EmptyState
            title="当前类型暂无模板"
            description="点击右上角「上传模板」导入 .docx 母版。"
          />
        </Card>
      ) : (
        <Card padding={0}>
          <Table
            data={filteredItems}
            columns={baseColumns}
            idKey="id"
            plugins={{ columnResize }}
          />
        </Card>
      )}

      <DocTemplateUploadDialog
        open={uploadOpen}
        onClose={() => setUploadOpen(false)}
        onUploaded={(message) => {
          void refresh()
          setFeedback({ status: 'success', message })
        }}
      />

      <DocTemplateVariablesDialog
        open={varsOpen}
        variables={listQuery.data?.variables ?? []}
        onClose={() => setVarsOpen(false)}
      />
    </VStack>
  )
}
