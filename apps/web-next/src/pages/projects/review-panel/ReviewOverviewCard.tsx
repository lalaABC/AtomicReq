import { Divider, Heading, HStack, Text, VStack } from '@astryxdesign/core'
import { Link } from '@astryxdesign/core/Link'
import type { ProjectDetail } from '../../../api/client'
import { PropertyBlock } from '../../../shared/ui'
import type { WorkspaceTab } from '../../../shell/router'
import { projectHref } from '../../../shell/router'
import { formatDateTime, formatHours } from '../projectMeta'
import type { Review } from './types'

export function ReviewOverviewCard({
  current,
  project,
  onNavigateTab,
}: {
  current: Review
  project: ProjectDetail
  onNavigateTab?: (tab: WorkspaceTab) => void
}) {
  const links: Array<{ key: WorkspaceTab; label: string }> = [
    { key: 'scope', label: `功能清单（${project.included_count}）` },
    {
      key: 'proto',
      label: `页面原型（${project.prototype_page_count ?? 0} 页）`,
    },
    {
      key: 'doc',
      label: `需求文档（${project.document_version_count ?? 0} 版）`,
    },
  ]
  return (
    <VStack gap={4}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Heading level={3}>送审单概览</Heading>
          {onNavigateTab && (
            <HStack gap={3} wrap="wrap" vAlign="center">
              {links.map((link) => (
                <Link
                  key={link.key}
                  href={projectHref(project.id, link.key)}
                  isStandalone
                  onClick={(event) => {
                    event.preventDefault()
                    onNavigateTab(link.key)
                  }}
                >
                  {link.label}
                </Link>
              ))}
            </HStack>
          )}
        </HStack>
        <Divider />
        <PropertyBlock
          items={[
            {
              label: '提交人',
              value: current.submitted_by_name || project.owner_name || '—',
              hint: `部门 ${project.department || '未分配部门'}`,
            },
            {
              label: '提交时间 / 版本',
              value: `R${current.version} · ${formatDateTime(current.submitted_at)}`,
              hint: current.reviewed_by_name
                ? `审批人 ${current.reviewed_by_name}`
                : null,
            },
            {
              label: '包含内容',
              value: `${project.included_count} 项需求 · ${project.prototype_page_count ?? 0} 页原型`,
              hint: `需求文档 ${project.document_version_count ?? 0} 版${
                project.industry ? ` · ${project.industry}` : ''
              }`,
            },
            {
              label: '提报工时',
              value: formatHours(current.total_hours_before),
              hint:
                current.total_hours_after !== null &&
                current.total_hours_after !== undefined
                  ? `核定后 ${formatHours(current.total_hours_after)}`
                  : '等待核定',
            },
          ]}
        />
        {(current.submit_comment || project.initial_brief) && (
          <>
            <Divider />
            <VStack gap={2}>
              {current.submit_comment && (
                <VStack gap={1}>
                  <Text type="supporting" weight="semibold">
                    送审说明
                  </Text>
                  <Text type="body" wordBreak="break-word">
                    {current.submit_comment}
                  </Text>
                </VStack>
              )}
              {project.initial_brief && (
                <VStack gap={1}>
                  <Text type="supporting" weight="semibold">
                    项目背景
                  </Text>
                  <Text type="supporting" maxLines={3} wordBreak="break-word">
                    {project.initial_brief}
                  </Text>
                </VStack>
              )}
            </VStack>
          </>
        )}
      </VStack>
    </VStack>
  )
}
