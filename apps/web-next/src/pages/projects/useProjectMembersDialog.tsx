import type { TableColumn } from '@astryxdesign/core'
import { Button, Text, VStack } from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import type { ProjectListItem } from '../../api/client'
import {
  addProjectMemberApi,
  fetchProjectMembers,
  type ProjectMemberItem,
  removeProjectMemberApi,
} from '../../api/projectMembers'

export function useProjectMembersDialog(
  setNotice: (notice: string | null) => void,
) {
  const queryClient = useQueryClient()
  const [memberProject, setMemberProject] = useState<ProjectListItem | null>(
    null,
  )
  const [selectedCandidateId, setSelectedCandidateId] = useState('')
  const [removingUserId, setRemovingUserId] = useState<string | null>(null)
  const [memberError, setMemberError] = useState<string | null>(null)

  const membersQuery = useQuery({
    queryKey: ['project-members', memberProject?.id],
    queryFn: () => fetchProjectMembers(memberProject!.id),
    enabled: Boolean(memberProject),
  })

  const memberCandidates = useMemo(
    () => membersQuery.data?.candidates ?? [],
    [membersQuery.data],
  )
  const effectiveCandidateId =
    selectedCandidateId &&
    memberCandidates.some((c) => c.id === selectedCandidateId)
      ? selectedCandidateId
      : (memberCandidates[0]?.id ?? '')

  const addMemberMutation = useMutation({
    mutationFn: (userId: string) =>
      addProjectMemberApi(memberProject!.id, userId),
    onSuccess: async (added) => {
      setMemberError(null)
      setSelectedCandidateId('')
      setNotice(
        `已将「${added.display_name}」加入项目「${memberProject?.name ?? ''}」成员列表`,
      )
      await queryClient.invalidateQueries({
        queryKey: ['project-members', memberProject?.id],
      })
    },
    onError: (err) => {
      setMemberError(err instanceof Error ? err.message : '添加项目成员失败')
    },
  })

  const removeMemberMutation = useMutation({
    mutationFn: (userId: string) => {
      setRemovingUserId(userId)
      return removeProjectMemberApi(memberProject!.id, userId)
    },
    onSuccess: async () => {
      setMemberError(null)
      setNotice(`已从项目「${memberProject?.name ?? ''}」移除该成员`)
      await queryClient.invalidateQueries({
        queryKey: ['project-members', memberProject?.id],
      })
    },
    onError: (err) => {
      setMemberError(err instanceof Error ? err.message : '移除项目成员失败')
    },
    onSettled: () => {
      setRemovingUserId(null)
    },
  })

  const memberColumns: TableColumn<ProjectMemberItem>[] = [
    {
      key: 'display_name',
      header: '成员姓名',
      width: proportional(1.5, { minWidth: 120 }),
      renderCell: (row) => (
        <VStack gap={4}>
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
      width: pixel(96),
      renderCell: (row) => (
        <Text type="supporting" maxLines={1}>
          {row.role || '成员'}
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
      width: pixel(84),
      align: 'end',
      renderCell: (row) => (
        <Button
          label="移除"
          variant="ghost"
          size="sm"
          isLoading={removingUserId === row.user_id}
          isDisabled={removeMemberMutation.isPending}
          onClick={() => removeMemberMutation.mutate(row.user_id)}
        />
      ),
    },
  ]

  return {
    memberProject,
    setMemberProject,
    memberError,
    setMemberError,
    selectedCandidateId,
    setSelectedCandidateId,
    removingUserId,
    membersQuery,
    memberCandidates,
    effectiveCandidateId,
    addMemberMutation,
    removeMemberMutation,
    memberColumns,
  }
}
