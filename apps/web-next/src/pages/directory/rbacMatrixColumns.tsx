import type { TableColumn } from '@astryxdesign/core'
import { HStack, Icon, Text, Token, VStack } from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import { CheckIcon } from '@heroicons/react/24/outline'
import { dataScopeLabel } from '../../api/governance'
import type { RbacRole } from '../../api/governanceRbac'

export type MatrixRow = {
  id: string
  domainLabel: string
  permCode: string
  permLabel: string
  description?: string
}

export function buildRbacMatrixColumns(
  roles: RbacRole[],
): TableColumn<MatrixRow>[] {
  const base: TableColumn<MatrixRow>[] = [
    {
      key: 'domain',
      header: '业务域',
      width: pixel(148),
      renderCell: (row) => (
        <Text type="supporting" weight="semibold">
          {row.domainLabel}
        </Text>
      ),
    },
    {
      key: 'perm',
      header: '权限项',
      width: proportional(1.6, { minWidth: 200 }),
      renderCell: (row) => (
        <VStack gap={0}>
          <Text type="body" weight="semibold">
            {row.permLabel}
          </Text>
          {row.description && (
            <Text type="supporting" maxLines={1}>
              {row.description}
            </Text>
          )}
        </VStack>
      ),
    },
  ]
  const roleCols: TableColumn<MatrixRow>[] = roles.map((role) => ({
    key: `role_${role.id}`,
    header: role.name,
    width: pixel(148),
    align: 'center' as const,
    renderCell: (row) => {
      if (row.permCode === '__data_scope__') {
        return (
          <HStack hAlign="center" vAlign="center">
            <Token size="sm" label={dataScopeLabel(role.data_scope)} />
          </HStack>
        )
      }
      return role.permissions.includes(row.permCode) ? (
        <HStack hAlign="center" vAlign="center">
          <Icon icon={CheckIcon} size="sm" color="success" />
        </HStack>
      ) : (
        <Text type="supporting">—</Text>
      )
    },
  }))
  return [...base, ...roleCols]
}
