import type { TableColumn } from '@astryxdesign/core'
import {
  Button,
  HStack,
  StatusDot,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Switch } from '@astryxdesign/core/Switch'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { UserInfo } from '../../api/client'
import { dataScopeLabel } from '../../api/governance'
import { roleLabel } from '../projects/projectMeta'

export type DirectoryMember = UserInfo & {
  is_active: boolean
}

export function buildMemberColumns({
  currentUserId,
  togglingId,
  onToggleActive,
  onEdit,
  onResetPassword,
}: {
  currentUserId: string
  togglingId: string | null
  onToggleActive: (member: DirectoryMember, nextActive: boolean) => void
  onEdit: (member: DirectoryMember) => void
  onResetPassword: (member: DirectoryMember) => void
}): TableColumn<DirectoryMember>[] {
  return [
    {
      key: 'display_name',
      header: '成员',
      width: proportional(1.4, { minWidth: 160 }),
      renderCell: (member) => (
        <VStack gap={0}>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="body" weight="semibold">
              {member.display_name}
            </Text>
            {member.is_superuser && <Token size="sm" label="主管理员" />}
          </HStack>
          <Text type="code" color="secondary">
            {member.email}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'department',
      header: '所属部门',
      width: pixel(150),
      renderCell: (member) => {
        const missing =
          member.data_scope === 'department' && !member.department?.trim()
        if (missing) {
          return (
            <HStack gap={1} vAlign="center">
              <StatusDot variant="warning" label="未分配部门" />
              <Text type="supporting">未分配部门</Text>
            </HStack>
          )
        }
        return (
          <Text type="body" color={member.department ? 'primary' : 'secondary'}>
            {member.department || '—'}
          </Text>
        )
      },
    },
    {
      key: 'roles',
      header: '角色',
      width: proportional(1.2, { minWidth: 160 }),
      renderCell: (member) => {
        const names =
          member.role_names && member.role_names.length > 0
            ? member.role_names
            : member.roles && member.roles.length > 0
              ? member.roles.map((code) => roleLabel(code))
              : [roleLabel(member.role)]
        return (
          <HStack gap={1} wrap="wrap">
            {names.map((labelText) => (
              <Token key={labelText} size="sm" label={labelText} />
            ))}
          </HStack>
        )
      },
    },
    {
      key: 'data_scope',
      header: '数据范围',
      width: pixel(96),
      renderCell: (member) => (
        <Text type="supporting">{dataScopeLabel(member.data_scope)}</Text>
      ),
    },
    {
      key: 'status',
      header: '状态',
      width: pixel(92),
      renderCell: (member) => {
        const locked = member.id === currentUserId || member.is_superuser
        return (
          <Switch
            label={`切换 ${member.display_name} 启用状态`}
            isLabelHidden
            size="sm"
            value={member.is_active}
            isDisabled={locked}
            disabledMessage={
              member.is_superuser ? '主管理员不可停用' : '不能停用当前登录账号'
            }
            isLoading={togglingId === member.id}
            onChange={(checked) => onToggleActive(member, checked)}
          />
        )
      },
    },
    {
      key: 'actions',
      header: '操作',
      width: pixel(172),
      align: 'end',
      resizable: false,
      renderCell: (member) => (
        <HStack gap={1} hAlign="end" wrap="nowrap">
          <Button
            size="sm"
            variant="secondary"
            label="编辑"
            onClick={() => onEdit(member)}
          />
          <Button
            size="sm"
            variant="ghost"
            label="重置密码"
            onClick={() => onResetPassword(member)}
          />
        </HStack>
      ),
    },
  ]
}
