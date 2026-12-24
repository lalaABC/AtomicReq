import type { TableColumn } from '@astryxdesign/core'
import { Button, HStack, Icon, Text, VStack } from '@astryxdesign/core'
import { Link } from '@astryxdesign/core/Link'
import { MoreMenu } from '@astryxdesign/core/MoreMenu'
import { pixel, proportional } from '@astryxdesign/core/Table'
import {
  ArchiveBoxIcon,
  ArrowUturnLeftIcon,
  UsersIcon,
} from '@heroicons/react/24/outline'
import type { ProjectListItem } from '../../api/client'
import { projectHref, type WorkspaceTab } from '../../shell/router'
import { ProjectStageLabel } from './ProjectStageLabel'
import {
  defaultTabForStage,
  formatDateTime,
  formatDays,
  formatHours,
} from './projectMeta'
import { isArchivedStage } from './projectsPageModel'

export function makeReviewQueueColumns(
  onOpen: (projectId: string, tab: WorkspaceTab) => void,
): TableColumn<ProjectListItem>[] {
  return [
    {
      key: 'name',
      header: '待审项目',
      width: proportional(1.8, { minWidth: 200 }),
      renderCell: (project) => (
        <VStack gap={1}>
          <Link href={projectHref(project.id, 'review')}>
            <Text type="body" weight="semibold" maxLines={1}>
              {project.name}
            </Text>
          </Link>
          <HStack gap={2} wrap="wrap">
            <Text type="code">{project.code}</Text>
            <Text type="supporting" maxLines={1}>
              {project.industry || '未设置行业'}
              {project.department ? ` · ${project.department}` : ''}
            </Text>
          </HStack>
        </VStack>
      ),
    },
    {
      key: 'submitter',
      header: '提交人 / 说明',
      width: proportional(1.5, { minWidth: 160 }),
      renderCell: (project) => (
        <VStack gap={1}>
          <Text type="body" weight="semibold" maxLines={1}>
            {project.submitted_by_name || project.owner_name || '—'}
          </Text>
          <Text type="supporting" maxLines={2} wordBreak="break-word">
            {project.submit_comment || '未填写送审说明'}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'content',
      header: '包含内容',
      width: pixel(190),
      renderCell: (project) => (
        <VStack gap={1}>
          <Text type="body" hasTabularNumbers>
            已纳入 {project.included_count} 项需求
          </Text>
          <Text type="supporting" hasTabularNumbers>
            原型 {project.prototype_page_count ?? 0} 页 · 文档{' '}
            {project.document_version_count ?? 0} 版
          </Text>
        </VStack>
      ),
    },
    {
      key: 'hours',
      header: '提报工时',
      width: pixel(110),
      align: 'end',
      renderCell: (project) => (
        <VStack gap={1}>
          <Text type="body" weight="semibold" hasTabularNumbers>
            {formatHours(project.total_hours)}
          </Text>
          <Text type="supporting" hasTabularNumbers>
            {formatDays(project.total_hours)}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'submitted_at',
      header: '提交时间',
      width: pixel(136),
      renderCell: (project) => (
        <Text type="supporting" hasTabularNumbers>
          {formatDateTime(project.submitted_at || project.updated_at)}
        </Text>
      ),
    },
    {
      key: 'action',
      header: '操作',
      width: pixel(112),
      align: 'end',
      resizable: false,
      renderCell: (project) => (
        <Button
          size="sm"
          variant="primary"
          label="进入审核"
          style={{ flexShrink: 0 }}
          onClick={() => onOpen(project.id, 'review')}
        />
      ),
    },
  ]
}

export function makeColumns(
  onOpen: (projectId: string, tab: WorkspaceTab) => void,
  onOpenMembers: (project: ProjectListItem) => void,
  onToggleArchive: (project: ProjectListItem) => void,
  canEdit: boolean,
): TableColumn<ProjectListItem>[] {
  return [
    {
      key: 'name',
      header: '项目名称',
      width: proportional(2.2, { minWidth: 220 }),
      renderCell: (project) => (
        <VStack gap={1}>
          <Link
            href={projectHref(project.id, defaultTabForStage(project.stage))}
          >
            <Text type="body" weight="semibold" maxLines={1}>
              {project.name}
            </Text>
          </Link>
          <HStack gap={2} wrap="wrap" vAlign="center">
            <Text type="code">{project.code}</Text>
            {project.region && (
              <Text type="supporting" maxLines={1}>
                {project.region}
              </Text>
            )}
          </HStack>
        </VStack>
      ),
    },
    {
      key: 'customer',
      header: '客户与行业',
      width: proportional(1.4, { minWidth: 140 }),
      renderCell: (project) => (
        <VStack gap={1}>
          <Text type="body" maxLines={1}>
            {project.customer_name || '未关联客户'}
          </Text>
          <Text type="supporting" maxLines={1}>
            {project.industry || '未设置行业'}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'stage',
      header: '当前进度',
      width: pixel(108),
      renderCell: (project) => <ProjectStageLabel stage={project.stage} />,
    },
    {
      key: 'requirements',
      header: '需求',
      width: pixel(80),
      align: 'end',
      renderCell: (project) => (
        <Text type="body" hasTabularNumbers>
          {project.included_count}/{project.requirement_count}
        </Text>
      ),
    },
    {
      key: 'hours',
      header: '预估总工时',
      width: pixel(108),
      align: 'end',
      renderCell: (project) => (
        <VStack gap={1}>
          <Text type="body" weight="semibold" hasTabularNumbers>
            {formatHours(project.total_hours)}
          </Text>
          <Text type="supporting" hasTabularNumbers>
            {formatDays(project.total_hours)}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'owner',
      header: '负责人',
      width: pixel(100),
      renderCell: (project) => (
        <Text type="body" color="secondary" maxLines={1}>
          {project.owner_name || '—'}
        </Text>
      ),
    },
    {
      key: 'updated',
      header: '最近更新',
      width: pixel(136),
      renderCell: (project) => (
        <Text type="supporting" hasTabularNumbers>
          {formatDateTime(project.updated_at)}
        </Text>
      ),
    },
    {
      key: 'actions',
      header: '操作',
      width: pixel(132),
      align: 'end',
      resizable: false,
      renderCell: (project) => {
        const archived = isArchivedStage(project.stage)
        return (
          <HStack gap={1} hAlign="end" vAlign="center" wrap="nowrap">
            <Button
              size="sm"
              variant="secondary"
              label="工作台"
              style={{ flexShrink: 0 }}
              onClick={() =>
                onOpen(project.id, defaultTabForStage(project.stage))
              }
            />
            {canEdit && (
              <MoreMenu
                label="更多操作"
                placement="below"
                alignment="end"
                items={[
                  {
                    id: 'manage-members',
                    label: '管理参与成员',
                    icon: <Icon icon={UsersIcon} size="sm" />,
                    onClick: () => onOpenMembers(project),
                  },
                  { type: 'divider' as const },
                  {
                    id: 'toggle-archive',
                    label: archived ? '恢复为活跃项目' : '归档项目',
                    icon: (
                      <Icon
                        icon={archived ? ArrowUturnLeftIcon : ArchiveBoxIcon}
                        size="sm"
                      />
                    ),
                    onClick: () => onToggleArchive(project),
                  },
                ]}
              />
            )}
          </HStack>
        )
      },
    },
  ]
}
