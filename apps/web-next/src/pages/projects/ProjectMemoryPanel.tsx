import {
  Button,
  HStack,
  Icon,
  IconButton,
  Spinner,
  Switch,
  Table,
  type TableColumn,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { MoreMenu } from '@astryxdesign/core/MoreMenu'
import { Selector } from '@astryxdesign/core/Selector'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { PencilSquareIcon } from '@heroicons/react/24/outline'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import {
  confirmProjectMemory,
  listProjectMemory,
  type ProjectMemoryItem,
  type ProjectMemoryListResponse,
  rejectProjectMemory,
  withdrawProjectMemory,
} from '../../api/client'
import { MetaStatusLabel } from '../../shared/ui'
import { MemoryFormDialog } from './projectMemoryDialog'
import { formatDateTime, type Tone } from './projectMeta'

/** 分组筛选的口径：业务大白话，不出现 scope_key 等研发术语。 */
const GROUP_LABELS: Record<string, string> = {
  exclusion: '范围红线（不做）',
  decision: '已拍板决策',
  waiver: '已知悉豁免',
  fact: '项目事实',
  preference: '项目偏好',
}

const STATUS_META: Record<
  ProjectMemoryItem['status'],
  { label: string; variant: Tone }
> = {
  pending: { label: '待确认', variant: 'warning' },
  active: { label: '已生效', variant: 'success' },
  rejected: { label: '已驳回', variant: 'error' },
  superseded: { label: '已取代', variant: 'neutral' },
  withdrawn: { label: '已撤回', variant: 'neutral' },
}

const SOURCE_LABELS: Record<ProjectMemoryItem['source'], string> = {
  system: '系统',
  human: '人工',
  ai: 'AI 提议',
  question: '问答提升',
  candidate_reject: '驳回提升',
  closure_review: '质检豁免',
}

type GroupKey = 'all' | 'exclusion' | 'decision' | 'waiver' | 'other'

function groupOf(item: ProjectMemoryItem): GroupKey {
  if (item.category === 'exclusion') return 'exclusion'
  if (item.category === 'decision') return 'decision'
  if (item.category === 'waiver') return 'waiver'
  return 'other'
}

export function ProjectMemoryPanel({
  projectId,
  revisionLocked = false,
}: {
  projectId: string
  revisionLocked?: boolean
}) {
  const queryClient = useQueryClient()
  const [group, setGroup] = useState<GroupKey>('all')
  const [showHistory, setShowHistory] = useState(false)
  const [createOpen, setCreateOpen] = useState(false)
  const [editing, setEditing] = useState<ProjectMemoryItem | null>(null)
  // 采纳/驳回/撤回失败时给出可见提示，不再静默吞错。
  const [actionError, setActionError] = useState<string | null>(null)

  const memoryQuery = useQuery({
    queryKey: ['project-memory', projectId, 'panel'],
    queryFn: () => listProjectMemory(projectId, { status: 'all' }),
    select: (data: ProjectMemoryListResponse) => data,
  })

  const items = useMemo(() => {
    const rows = memoryQuery.data?.items ?? []
    return rows
      .filter((item) =>
        showHistory
          ? true
          : item.status === 'active' || item.status === 'pending',
      )
      .filter((item) => (group === 'all' ? true : groupOf(item) === group))
  }, [memoryQuery.data, group, showHistory])

  const stats = memoryQuery.data?.stats
  const pendingCount = stats?.pending_count ?? 0
  const activeCount = stats?.total_active ?? 0

  const columns = useMemo<TableColumn<ProjectMemoryItem>[]>(() => {
    const invalidate = () => {
      void queryClient.invalidateQueries({
        queryKey: ['project-memory', projectId],
      })
      void queryClient.invalidateQueries({
        queryKey: ['scope-closure-review', projectId],
      })
    }
    const act = (fn: () => Promise<unknown>) => async () => {
      try {
        setActionError(null)
        await fn()
        invalidate()
      } catch (error) {
        setActionError(
          error instanceof Error ? error.message : '操作失败，请稍后重试',
        )
      }
    }
    return [
      {
        key: 'title',
        header: '标题 / 口径',
        width: proportional(3, { minWidth: 320 }),
        renderCell: (item) => (
          <VStack gap={0}>
            {item.title ? (
              <Text type="body" weight="semibold">
                {item.title}
              </Text>
            ) : null}
            <Text type="supporting" textWrap="wrap">
              {item.content}
            </Text>
          </VStack>
        ),
      },
      {
        key: 'category',
        header: '类别',
        width: pixel(132),
        renderCell: (item) => (
          <Token
            label={GROUP_LABELS[item.category] ?? item.category}
            color={item.category === 'exclusion' ? 'red' : 'gray'}
            size="sm"
          />
        ),
      },
      {
        key: 'source',
        header: '来源',
        width: pixel(92),
        renderCell: (item) => (
          <Text type="supporting">
            {SOURCE_LABELS[item.source] ?? item.source}
          </Text>
        ),
      },
      {
        key: 'status',
        header: '状态',
        width: pixel(96),
        renderCell: (item) => {
          const meta = STATUS_META[item.status] ?? {
            label: item.status,
            variant: 'neutral' as Tone,
          }
          return <MetaStatusLabel meta={meta} />
        },
      },
      {
        key: 'updated_at',
        header: '更新时间',
        width: pixel(132),
        renderCell: (item) => (
          <Text type="supporting" hasTabularNumbers>
            {formatDateTime(item.updated_at)}
          </Text>
        ),
      },
      {
        key: 'actions',
        header: '',
        width: pixel(148),
        renderCell: (item) => {
          if (item.status === 'pending') {
            return (
              <HStack gap={1}>
                <Button
                  label="采纳"
                  variant="secondary"
                  size="sm"
                  isDisabled={revisionLocked}
                  onClick={() =>
                    void act(() => confirmProjectMemory(projectId, item.id))()
                  }
                  tooltip="采纳这条 AI 提议为生效口径"
                />
                <MoreMenu
                  label="记忆操作"
                  size="sm"
                  placement="below"
                  alignment="end"
                  items={[
                    {
                      id: 'reject',
                      label: '驳回提议',
                      isDisabled: revisionLocked,
                      onClick: () =>
                        void act(() =>
                          rejectProjectMemory(projectId, item.id),
                        )(),
                    },
                  ]}
                />
              </HStack>
            )
          }
          if (item.status === 'active') {
            return (
              <HStack gap={1}>
                <IconButton
                  label="编辑"
                  aria-label="编辑项目记忆"
                  tooltip="编辑会生成新版本并取代旧口径"
                  variant="ghost"
                  size="sm"
                  isDisabled={revisionLocked}
                  icon={<Icon icon={PencilSquareIcon} size="sm" />}
                  onClick={() => setEditing(item)}
                />
                <MoreMenu
                  label="记忆操作"
                  size="sm"
                  placement="below"
                  alignment="end"
                  items={[
                    {
                      id: 'withdraw',
                      label: '撤回口径',
                      isDisabled: revisionLocked,
                      onClick: () =>
                        void act(() =>
                          withdrawProjectMemory(projectId, item.id),
                        )(),
                    },
                  ]}
                />
              </HStack>
            )
          }
          return <Text type="supporting">—</Text>
        },
      },
    ]
  }, [projectId, revisionLocked, queryClient])

  if (memoryQuery.isPending) {
    return (
      <HStack hAlign="center" padding={10}>
        <Spinner label="正在读取项目记忆…" />
      </HStack>
    )
  }
  if (memoryQuery.isError) {
    return (
      <Banner
        status="error"
        title="项目记忆读取失败"
        description={
          memoryQuery.error instanceof Error
            ? memoryQuery.error.message
            : '请稍后重试'
        }
        endContent={
          <Button
            label="重试"
            size="sm"
            variant="ghost"
            isLoading={memoryQuery.isFetching}
            onClick={() => void memoryQuery.refetch()}
          />
        }
      />
    )
  }

  return (
    <VStack gap={3}>
      <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
        <HStack gap={2} vAlign="center">
          <Text type="body" weight="semibold">
            项目记忆
          </Text>
          <Text type="supporting" hasTabularNumbers>
            生效 {activeCount} 条
            {pendingCount > 0 ? ` · 待确认 ${pendingCount} 条` : ''}
          </Text>
        </HStack>
        <HStack gap={2} vAlign="center">
          <Switch
            label="显示历史被取代条目"
            value={showHistory}
            onChange={setShowHistory}
            size="sm"
          />
          <Button
            label="新增记忆"
            variant="secondary"
            size="sm"
            isDisabled={revisionLocked}
            onClick={() => setCreateOpen(true)}
            tooltip={
              revisionLocked
                ? '当前修订已锁定，不能新增'
                : '把新口径写进项目记忆'
            }
          />
        </HStack>
      </HStack>
      {actionError && (
        <Banner
          status="error"
          title="记忆操作失败"
          description={actionError}
          isDismissable
          onDismiss={() => setActionError(null)}
        />
      )}
      {pendingCount > 0 && (
        <Banner
          status="warning"
          title={`有 ${pendingCount} 条 AI 提议待确认`}
          description="AI 提议的口径经人工确认后才生效；可在下方列表逐条采纳或驳回。"
        />
      )}
      <Selector
        label="按类别筛选项目记忆"
        isLabelHidden
        size="sm"
        value={group}
        onChange={(value) => setGroup(value as GroupKey)}
        options={[
          { value: 'all', label: '全部类别' },
          { value: 'exclusion', label: '范围红线（不做）' },
          { value: 'decision', label: '已拍板决策' },
          { value: 'waiver', label: '已知悉豁免' },
          { value: 'other', label: '事实与偏好' },
        ]}
      />
      {items.length === 0 ? (
        <Banner
          status="info"
          title="这一类还没有记忆"
          description="改项目属性、答复澄清问题或在质检里豁免缺口时，会自动沉淀到这里。"
        />
      ) : (
        <Table
          idKey="id"
          density="compact"
          textOverflow="wrap"
          data={items}
          columns={columns}
          aria-label="项目记忆条目"
        />
      )}
      {createOpen && (
        <MemoryFormDialog
          projectId={projectId}
          mode="create"
          editing={null}
          revisionLocked={revisionLocked}
          onClose={() => setCreateOpen(false)}
        />
      )}
      {editing && (
        <MemoryFormDialog
          projectId={projectId}
          mode="edit"
          editing={editing}
          revisionLocked={revisionLocked}
          onClose={() => setEditing(null)}
        />
      )}
    </VStack>
  )
}
