import type { TableColumn } from '@astryxdesign/core'
import { Button, Card, Icon, Table, Text, VStack } from '@astryxdesign/core'
import { Drawer, DrawerHeader } from '@astryxdesign/core/Drawer'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { proportional } from '@astryxdesign/core/Table'
import { ArrowUturnLeftIcon } from '@heroicons/react/24/outline'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { updateProjectRequirement } from '../../../api/batch1'
import type { ProjectDetail, ProjectRequirement } from '../../../api/client'
import { projectKey } from '../../../api/queryKeys'
import { formatHours } from '../projectMeta'

function moduleParts(modulePath: string | null): string[] {
  if (!modulePath) return ['未归类模块']
  return modulePath
    .split(/[/>]/)
    .map((part) => part.trim())
    .filter(Boolean)
}

export function RecycleDrawer({
  project,
  excludedRequirements,
  isOpen,
  onOpenChange,
  onRestored,
}: {
  project: ProjectDetail
  excludedRequirements: ProjectRequirement[]
  isOpen: boolean
  onOpenChange: (open: boolean) => void
  onRestored: (message: string) => void
}) {
  const queryClient = useQueryClient()
  const [restoringId, setRestoringId] = useState<string | null>(null)
  const restoreRequirementMutation = useMutation({
    mutationFn: (requirement: ProjectRequirement) => {
      setRestoringId(requirement.id)
      return updateProjectRequirement(project.id, requirement.id, {
        status: 'included',
      })
    },
    onSuccess: async (_updated, requirement) => {
      onRestored(
        `已从回收区恢复「${requirement.name}」纳入本期范围，并同步刷新工时汇总。`,
      )
      await queryClient.invalidateQueries({ queryKey: projectKey(project.id) })
      if (excludedRequirements.length <= 1) {
        onOpenChange(false)
      }
    },
    onSettled: () => {
      setRestoringId(null)
    },
  })
  const recycleColumns: TableColumn<ProjectRequirement>[] = [
    {
      key: 'code',
      header: '编号',
      width: proportional(1, { minWidth: 110 }),
      renderCell: (row) => (
        <Text type="code" maxLines={1}>
          {row.code}
        </Text>
      ),
    },
    {
      key: 'name',
      header: '功能名称 / 模块',
      width: proportional(2, { minWidth: 160 }),
      renderCell: (row) => (
        <VStack gap={1}>
          <Text type="body" weight="semibold" maxLines={1}>
            {row.name}
          </Text>
          <Text type="supporting" maxLines={1}>
            {moduleParts(row.custom_module_path || row.module_path).join(' / ')}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'hours',
      header: '工时',
      width: proportional(1, { minWidth: 72 }),
      align: 'end',
      renderCell: (row) => (
        <Text type="body" hasTabularNumbers>
          {formatHours(row.estimate_total)}
        </Text>
      ),
    },
    {
      key: 'actions',
      header: '操作',
      width: proportional(1, { minWidth: 108 }),
      align: 'end',
      renderCell: (row) => (
        <Button
          label="恢复纳入"
          variant="secondary"
          size="sm"
          icon={<Icon icon={ArrowUturnLeftIcon} size="sm" />}
          isLoading={restoringId === row.id}
          onClick={() => restoreRequirementMutation.mutate(row)}
        />
      ),
    },
  ]
  return (
    <Drawer
      label="回收区"
      isOpen={isOpen}
      onOpenChange={onOpenChange}
      width="min(42rem, 96vw)"
      padding={0}
    >
      <VStack gap={0}>
        <DrawerHeader
          title={`暂不纳入回收区（${excludedRequirements.length} 项）`}
          subtitle="恢复后重新计入本期范围与工时汇总"
          onOpenChange={onOpenChange}
        />
        <VStack gap={3} padding={4} isScrollable>
          {excludedRequirements.length === 0 ? (
            <EmptyState
              title="回收区为空"
              description="从清单中移出本期的需求会出现在这里。"
            />
          ) : (
            <Card padding={0}>
              <Table
                data={excludedRequirements}
                columns={recycleColumns}
                idKey="id"
                density="compact"
                hasHover
              />
            </Card>
          )}
        </VStack>
      </VStack>
    </Drawer>
  )
}
