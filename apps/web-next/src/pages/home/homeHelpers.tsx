import type { TableColumn } from '@astryxdesign/core'
import { Link, Text, VStack } from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { ProjectListItem } from '../../api/client'
import { projectHref } from '../../shell/router'
import {
  defaultTabForStage,
  formatDays,
  formatHours,
} from '../projects/projectMeta'
import { ProjectStageLabel } from './ProjectStageLabel'

export type RecentFilter = 'all' | 'active_comm' | 'review_locked'

export function isReviewStage(stage: string): boolean {
  return stage === 'review' || stage === 'pending_review'
}

export function isActiveCommStage(stage: string): boolean {
  return [
    'lead',
    'qualified',
    'scoping',
    'quoted',
    'revising',
    'prototyping',
  ].includes(stage)
}

export function defaultProjectCode(): string {
  return `PRJ-${Date.now().toString(36).slice(-5).toUpperCase()}`
}

export function projectColumns(): TableColumn<ProjectListItem>[] {
  return [
    {
      key: 'project',
      header: '项目名称与所属行业',
      width: proportional(2, { minWidth: 214 }),
      renderCell: (project) => (
        <VStack gap={1} style={{ minWidth: 0 }}>
          <Text
            type="body"
            weight="semibold"
            maxLines={1}
            wordBreak="break-word"
          >
            {project.name}
          </Text>
          <Text type="supporting" maxLines={1} wordBreak="break-word">
            {project.code} ·{' '}
            {project.industry || project.customer_name || '未设置行业'}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'stage',
      header: '当前阶段',
      width: pixel(98),
      renderCell: (project) => <ProjectStageLabel stage={project.stage} />,
    },
    {
      key: 'requirements',
      header: '标准 / 变体',
      width: pixel(114),
      renderCell: (project) => (
        <VStack gap={1}>
          <Text type="body" hasTabularNumbers maxLines={1}>
            {project.included_count} / {project.requirement_count} 项纳入
          </Text>
          <Text type="supporting" hasTabularNumbers maxLines={1}>
            {project.requirement_count
              ? `标准 ${project.standard_count ?? 0} · 变体 ${project.variant_count ?? 0}`
              : '尚未生成清单'}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'hours',
      header: '预估总工时',
      width: pixel(86),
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
      key: 'action',
      header: '快捷进入',
      width: pixel(88),
      align: 'end',
      renderCell: (project) => (
        <Link
          href={projectHref(project.id, defaultTabForStage(project.stage))}
          isStandalone
        >
          工作台
        </Link>
      ),
    },
  ]
}
