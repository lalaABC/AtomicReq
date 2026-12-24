import type { TableColumn } from '@astryxdesign/core'
import { Card, HStack, Table, Text, VStack } from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { ProjectDetail, ProjectRequirement } from '../../../api/client'
import {
  ESTIMATE_ROLES,
  estimateRoleLabel,
  formatDays,
  formatHours,
  isEstimatePending,
} from '../projectMeta'

/** 逐需求 × 五岗位工时总览（演示态隐藏，属于内部成本）。 */
export function HoursView({ project }: { project: ProjectDetail }) {
  const rows = project.requirements
  const columns: TableColumn<ProjectRequirement>[] = [
    {
      key: 'name',
      header: '功能',
      width: proportional(2, { minWidth: 180 }),
      renderCell: (row) => (
        <VStack gap={1}>
          <Text type="body" weight="semibold" maxLines={1}>
            {row.name}
          </Text>
          <Text type="supporting" maxLines={1}>
            {row.module_path || '未归类模块'}
          </Text>
        </VStack>
      ),
    },
    ...ESTIMATE_ROLES.map((role) => ({
      key: role,
      header: estimateRoleLabel(role),
      width: pixel(64),
      align: 'end' as const,
      renderCell: (row: ProjectRequirement) => (
        <Text type="body" hasTabularNumbers>
          {Number(row.estimate?.[role] ?? 0)}
        </Text>
      ),
    })),
    {
      key: 'total',
      header: '小计',
      width: pixel(72),
      align: 'end',
      renderCell: (row) =>
        isEstimatePending(row) ? (
          <Text type="supporting">待审查评估</Text>
        ) : (
          <Text type="body" weight="semibold" hasTabularNumbers>
            {formatHours(row.estimate_total)}
          </Text>
        ),
    },
  ]
  return (
    <VStack gap={3}>
      <Card padding={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={4}>
          <HStack gap={4} vAlign="center" wrap="wrap">
            <VStack gap={4}>
              <Text type="supporting">合计工时</Text>
              <Text type="body" weight="semibold" hasTabularNumbers>
                {formatHours(project.total_hours)}
              </Text>
            </VStack>
            <VStack gap={4}>
              <Text type="supporting">折算人天</Text>
              <Text type="body" weight="semibold" hasTabularNumbers>
                {formatDays(project.total_hours)}
              </Text>
            </VStack>
            <Text type="supporting">
              R{project.revision} ·{' '}
              {project.approved_hash ? '批准快照' : '本期范围'} · 共{' '}
              {rows.length} 项需求
            </Text>
          </HStack>
          <HStack gap={4} vAlign="center" wrap="wrap">
            {ESTIMATE_ROLES.map((role) => (
              <VStack key={role} gap={4}>
                <Text type="supporting">{estimateRoleLabel(role)}</Text>
                <Text type="body" weight="semibold" hasTabularNumbers>
                  {formatHours(project.totals?.[role] ?? 0)}
                </Text>
              </VStack>
            ))}
          </HStack>
        </HStack>
      </Card>
      <Card padding={0}>
        <Table
          data={rows}
          columns={columns}
          idKey="id"
          density="compact"
          hasHover
        />
      </Card>
    </VStack>
  )
}
