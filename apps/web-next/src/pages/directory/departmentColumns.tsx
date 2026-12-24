import type { TableColumn } from '@astryxdesign/core'
import { Button, HStack, Text, Token, VStack } from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { DepartmentItem } from '../../api/governanceRbac'
import { formatDateTime, roleLabel } from '../projects/projectMeta'

export function buildDepartmentColumns({
  onEdit,
  onDelete,
}: {
  onEdit: (dept: DepartmentItem) => void
  onDelete: (dept: DepartmentItem) => void
}): TableColumn<DepartmentItem>[] {
  return [
    {
      key: 'name',
      header: '部门名称',
      width: proportional(1.4, { minWidth: 160 }),
      renderCell: (dept) => (
        <VStack gap={0}>
          <Text type="body" weight="semibold">
            {dept.name}
          </Text>
          {dept.description && (
            <Text type="supporting" maxLines={1}>
              {dept.description}
            </Text>
          )}
        </VStack>
      ),
    },
    {
      key: 'members',
      header: '部门成员',
      width: proportional(2, { minWidth: 220 }),
      renderCell: (dept) => {
        const list = dept.members ?? []
        if (list.length === 0) {
          return <Text type="supporting">暂无成员</Text>
        }
        return (
          <HStack gap={1} wrap="wrap" vAlign="center">
            {list.slice(0, 5).map((member) => (
              <Token
                key={member.id}
                size="sm"
                label={`${member.display_name} · ${roleLabel(member.role)}`}
              />
            ))}
            {list.length > 5 && (
              <Text type="supporting" hasTabularNumbers>
                等 {list.length} 人
              </Text>
            )}
          </HStack>
        )
      },
    },
    {
      key: 'counts',
      header: '成员 / 活跃项目',
      width: pixel(148),
      align: 'end',
      renderCell: (dept) => (
        <Text type="body" hasTabularNumbers>
          {dept.member_count} 人 · {dept.project_count} 个项目
        </Text>
      ),
    },
    {
      key: 'created_at',
      header: '创建时间',
      width: pixel(140),
      renderCell: (dept) => (
        <Text type="supporting" hasTabularNumbers>
          {formatDateTime(dept.created_at)}
        </Text>
      ),
    },
    {
      key: 'actions',
      header: '操作',
      width: pixel(144),
      align: 'end',
      resizable: false,
      renderCell: (dept) => (
        <HStack gap={1} hAlign="end" wrap="nowrap">
          <Button
            size="sm"
            variant="secondary"
            label="编辑"
            onClick={() => onEdit(dept)}
          />
          <Button
            size="sm"
            variant="ghost"
            label="删除"
            onClick={() => onDelete(dept)}
          />
        </HStack>
      ),
    },
  ]
}
