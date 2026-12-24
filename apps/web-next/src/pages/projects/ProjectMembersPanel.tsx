import {
  Button,
  Card,
  Grid,
  HStack,
  Spinner,
  StackItem,
  Table,
  type TableColumn,
  Text,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Selector } from '@astryxdesign/core/Selector'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import type { ProjectDetail } from '../../api/client'
import {
  addProjectMemberApi,
  fetchProjectMembers,
  type ProjectMemberItem,
  removeProjectMemberApi,
} from '../../api/projectMembers'
import { roleLabel } from './projectMeta'

/**
 * 「项目信息与成员」子项：元信息只读展示，成员管理复用现有后端接口，
 * 与「全部项目」页的成员弹窗同一套读写，不另起一份状态。
 */
export function ProjectMembersPanel({ project }: { project: ProjectDetail }) {
  const queryClient = useQueryClient()
  const membersQuery = useQuery({
    queryKey: ['project-members', project.id],
    queryFn: () => fetchProjectMembers(project.id),
  })
  const [selectedCandidateId, setSelectedCandidateId] = useState('')
  const [memberError, setMemberError] = useState<string | null>(null)
  const candidates = useMemo(
    () => membersQuery.data?.candidates ?? [],
    [membersQuery.data],
  )
  const effectiveCandidateId =
    selectedCandidateId && candidates.some((c) => c.id === selectedCandidateId)
      ? selectedCandidateId
      : (candidates[0]?.id ?? '')

  const addMember = useMutation({
    mutationFn: (userId: string) => addProjectMemberApi(project.id, userId),
    onSuccess: async () => {
      setMemberError(null)
      setSelectedCandidateId('')
      await queryClient.invalidateQueries({
        queryKey: ['project-members', project.id],
      })
    },
    onError: (error) =>
      setMemberError(
        error instanceof Error ? error.message : '添加项目成员失败',
      ),
  })
  const removeMember = useMutation({
    mutationFn: (userId: string) => removeProjectMemberApi(project.id, userId),
    onSuccess: async () => {
      setMemberError(null)
      await queryClient.invalidateQueries({
        queryKey: ['project-members', project.id],
      })
    },
    onError: (error) =>
      setMemberError(
        error instanceof Error ? error.message : '移除项目成员失败',
      ),
  })

  const memberColumns: TableColumn<ProjectMemberItem>[] = [
    {
      key: 'display_name',
      header: '成员姓名',
      width: proportional(1.5, { minWidth: 120 }),
      renderCell: (row) => (
        <VStack gap={1}>
          <Text type="body" weight="semibold" maxLines={1}>
            {row.display_name}
          </Text>
          {row.email && (
            <Text type="supporting" maxLines={1}>
              {row.email}
            </Text>
          )}
        </VStack>
      ),
    },
    {
      key: 'role',
      header: '角色',
      width: pixel(120),
      renderCell: (row) => (
        <Text type="supporting" maxLines={1}>
          {row.role ? roleLabel(row.role) : '成员'}
        </Text>
      ),
    },
    {
      key: 'department',
      header: '部门',
      width: pixel(120),
      renderCell: (row) => (
        <Text type="supporting" maxLines={1}>
          {row.department || '—'}
        </Text>
      ),
    },
    {
      key: 'action',
      header: '操作',
      width: pixel(88),
      align: 'end',
      renderCell: (row) => (
        <Button
          label="移除"
          variant="secondary"
          size="sm"
          isLoading={removeMember.isPending}
          isDisabled={row.user_id === project.owner_id}
          tooltip={
            row.user_id === project.owner_id ? '项目负责人不可移除' : undefined
          }
          onClick={() => removeMember.mutate(row.user_id)}
        />
      ),
    },
  ]

  return (
    <VStack gap={3}>
      <Card padding={4}>
        <VStack gap={3}>
          <Text type="body" weight="semibold">
            项目信息
          </Text>
          <Grid columns={{ minWidth: 200, max: 3 }} gap={3}>
            <VStack gap={1}>
              <Text type="supporting">项目编号</Text>
              <Text type="code">{project.code}</Text>
            </VStack>
            <VStack gap={1}>
              <Text type="supporting">客户</Text>
              <Text type="body">{project.customer_name || '未关联客户'}</Text>
            </VStack>
            <VStack gap={1}>
              <Text type="supporting">所属行业</Text>
              <Text type="body">{project.industry || '未设置行业'}</Text>
            </VStack>
            <VStack gap={1}>
              <Text type="supporting">商务负责人</Text>
              <Text type="body">{project.owner_name || '未指定'}</Text>
            </VStack>
            <VStack gap={1}>
              <Text type="supporting">区域 / 部门</Text>
              <Text type="body">
                {[project.region, project.department]
                  .filter(Boolean)
                  .join(' · ') || '—'}
              </Text>
            </VStack>
            <VStack gap={1}>
              <Text type="supporting">业务日期</Text>
              <Text type="body">{project.business_date || '—'}</Text>
            </VStack>
          </Grid>
        </VStack>
      </Card>
      <Card padding={4}>
        <VStack gap={3}>
          <Text type="body" weight="semibold">
            参与成员
          </Text>
          {memberError && (
            <Banner
              status="error"
              title="成员操作失败"
              description={memberError}
              isDismissable
              onDismiss={() => setMemberError(null)}
            />
          )}
          {membersQuery.isError && (
            <Banner
              status="error"
              title="读取成员列表失败"
              description={
                membersQuery.error instanceof Error
                  ? membersQuery.error.message
                  : '请稍后重试'
              }
            />
          )}
          <HStack gap={2} vAlign="end" wrap="wrap">
            <StackItem size="fill">
              {membersQuery.isPending ? (
                <Spinner label="正在加载可添加同事…" />
              ) : (
                <Selector
                  label="选择同事"
                  width="100%"
                  value={effectiveCandidateId}
                  onChange={setSelectedCandidateId}
                  isDisabled={candidates.length === 0}
                  options={
                    candidates.length === 0
                      ? [{ value: '', label: '暂无可添加的同事' }]
                      : candidates.map((user) => ({
                          value: user.id,
                          label: `${user.display_name}（${user.email}）`,
                        }))
                  }
                />
              )}
            </StackItem>
            <Button
              label="添加成员"
              variant="primary"
              size="sm"
              isLoading={addMember.isPending}
              isDisabled={!effectiveCandidateId || addMember.isPending}
              onClick={() => addMember.mutate(effectiveCandidateId)}
            />
          </HStack>
          {membersQuery.isPending ? (
            <HStack hAlign="center" padding={4}>
              <Spinner label="正在读取项目成员…" />
            </HStack>
          ) : (membersQuery.data?.items.length ?? 0) === 0 ? (
            <EmptyState
              title="暂未添加协作参与成员"
              description="从上方选择同事加入协作。"
            />
          ) : (
            <Card padding={0}>
              <Table
                data={membersQuery.data?.items ?? []}
                columns={memberColumns}
                idKey="id"
                density="compact"
                hasHover
              />
            </Card>
          )}
        </VStack>
      </Card>
    </VStack>
  )
}
