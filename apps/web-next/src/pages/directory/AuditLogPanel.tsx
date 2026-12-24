import type { TableColumn } from '@astryxdesign/core'
import {
  Button,
  Card,
  HStack,
  Table,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Selector } from '@astryxdesign/core/Selector'
import { Spinner } from '@astryxdesign/core/Spinner'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { request } from '../../api/client'
import { useTableResize } from '../../shared/ui'

type AuditEvent = {
  id: string
  actor_id: string | null
  role: string | null
  at: string
  object_type: string
  object_id: string | null
  action: string
  before?: unknown
  after?: unknown
  reason?: string | null
}

const OBJECT_TYPE_ALL = ''

const OBJECT_TYPES = [
  'project',
  'requirement',
  'atom',
  'module',
  'baseline',
  'candidate',
  'user',
  'role',
  'agent',
]

function summarize(event: AuditEvent): string {
  const parts: string[] = []
  if (event.reason) parts.push(event.reason)
  const keys = (value: unknown) =>
    value && typeof value === 'object' ? Object.keys(value) : []
  const changed = Array.from(
    new Set([...keys(event.before), ...keys(event.after)]),
  )
  if (changed.length > 0)
    parts.push(`变更字段：${changed.slice(0, 6).join('、')}`)
  return parts.join(' · ') || '无变更摘要'
}

function formatTime(value: string): string {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? value : date.toLocaleString('zh-CN')
}

async function fetchAudit(
  objectType: string,
  limit: number,
): Promise<AuditEvent[]> {
  const params = new URLSearchParams({ limit: String(limit) })
  if (objectType) params.set('object_type', objectType)
  const query = params.toString()
  try {
    return await request<AuditEvent[]>(`/audit?${query}`)
  } catch {
    // 兼容仅暴露 /audit-events 的后端版本
    return request<AuditEvent[]>(`/audit-events?${query}`)
  }
}

/** 安全审计日志：按对象类型 / 动作筛选的密集表格。 */
export function AuditLogPanel() {
  const [objectType, setObjectType] = useState(OBJECT_TYPE_ALL)
  const [action, setAction] = useState('')

  const events = useQuery({
    queryKey: ['governance', 'audit', objectType],
    queryFn: () => fetchAudit(objectType, 200),
  })

  const keyword = action.trim().toLowerCase()
  const rows = (events.data ?? []).filter(
    (event) => !keyword || event.action.toLowerCase().includes(keyword),
  )

  const columns: TableColumn<AuditEvent>[] = useMemo(
    () => [
      {
        key: 'at',
        header: '时间',
        width: pixel(180),
        renderCell: (event) => (
          <Text type="body" hasTabularNumbers>
            {formatTime(event.at)}
          </Text>
        ),
      },
      {
        key: 'actor',
        header: '操作人',
        width: pixel(160),
        renderCell: (event) => (
          <Text type="code" maxLines={1}>
            {event.actor_id ?? '系统'}
            {event.role ? ` · ${event.role}` : ''}
          </Text>
        ),
      },
      {
        key: 'object_type',
        header: '对象类型',
        width: pixel(120),
        renderCell: (event) => <Text type="body">{event.object_type}</Text>,
      },
      {
        key: 'action',
        header: '动作',
        width: pixel(140),
        renderCell: (event) => <Text type="body">{event.action}</Text>,
      },
      {
        key: 'summary',
        header: '变更摘要',
        width: proportional(1, { minWidth: 240 }),
        renderCell: (event) => (
          <Text type="supporting" maxLines={2}>
            {summarize(event)}
          </Text>
        ),
      },
    ],
    [],
  )
  const { columnResize, resetWidths, hasCustomWidths } = useTableResize(
    'audit_logs',
    columns,
  )

  return (
    <VStack gap={3}>
      <HStack gap={2} wrap="wrap" vAlign="end" hAlign="between">
        <HStack gap={2} wrap="wrap" vAlign="end">
          <Selector
            label="对象类型"
            size="sm"
            value={objectType}
            onChange={setObjectType}
            options={[
              { value: OBJECT_TYPE_ALL, label: '全部类型' },
              ...OBJECT_TYPES.map((value) => ({ value, label: value })),
            ]}
          />
          <TextInput
            label="动作"
            size="sm"
            value={action}
            hasClear
            onChange={setAction}
            placeholder="按动作关键字筛选"
          />
          <Button
            size="sm"
            variant="secondary"
            label="刷新"
            isDisabled={events.isFetching}
            onClick={() => events.refetch()}
          />
        </HStack>
        {hasCustomWidths && (
          <Button
            size="sm"
            variant="ghost"
            label="重置列宽"
            onClick={resetWidths}
          />
        )}
      </HStack>

      {events.isPending ? (
        <HStack hAlign="center" padding={8}>
          <Spinner label="正在读取审计日志…" />
        </HStack>
      ) : events.isError ? (
        <Banner
          status="error"
          title="审计日志读取失败"
          description={events.error.message}
        />
      ) : (
        <Card padding={0}>
          <Table
            idKey="id"
            data={rows}
            columns={columns}
            density="compact"
            hasHover
            plugins={{ columnResize }}
            emptyState={<Text type="body">暂无匹配的审计记录</Text>}
          />
        </Card>
      )}
    </VStack>
  )
}
