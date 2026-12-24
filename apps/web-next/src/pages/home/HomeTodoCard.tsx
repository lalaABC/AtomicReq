import {
  Badge,
  Button,
  Card,
  Divider,
  HStack,
  Link,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Fragment } from 'react'
import type { ProjectListItem } from '../../api/client'
import {
  candidatesHref,
  navigate,
  projectHref,
  reviewQueueHref,
} from '../../shell/router'
import { formatHours } from '../projects/projectMeta'

type TodoEntry = {
  key: string
  tag: string
  tagVariant: 'warning' | 'token'
  title: string
  meta: string
  actionLabel: string
  onAction: () => void
  accentColor: string
}

export function HomeTodoCard({
  pendingReviewProjects,
  allowApproveReview,
  confirmProject,
  questionSummary,
  allowReviewCandidates,
  pendingCandidates,
}: {
  pendingReviewProjects: ProjectListItem[]
  allowApproveReview: boolean
  confirmProject?: ProjectListItem
  questionSummary: {
    data?: { by_project?: Record<string, number> }
  }
  allowReviewCandidates: boolean
  pendingCandidates: number
}) {
  const entries: TodoEntry[] = []

  for (const item of pendingReviewProjects.slice(0, 4)) {
    entries.push({
      key: `review-${item.id}`,
      tag: '待工时评审',
      tagVariant: 'warning',
      title: item.name,
      meta: `${item.code} · ${item.included_count} 项 · ${formatHours(item.total_hours)}`,
      actionLabel: '审核',
      onAction: () => navigate(projectHref(item.id, 'review')),
      accentColor: 'var(--color-warning)',
    })
  }

  if (confirmProject) {
    const count = questionSummary.data?.by_project?.[confirmProject.id] ?? 0
    if (count > 0) {
      entries.push({
        key: `question-${confirmProject.id}`,
        tag: '待找客户确认',
        tagVariant: 'warning',
        title: confirmProject.name,
        meta: `${confirmProject.code} · ${count} 项必答题未答`,
        actionLabel: '补充',
        onAction: () =>
          navigate(`${projectHref(confirmProject.id, 'scope')}&focus=question`),
        accentColor: 'var(--color-error)',
      })
    }
  }

  if (allowReviewCandidates && pendingCandidates > 0) {
    entries.push({
      key: 'candidates',
      tag: '入库待审',
      tagVariant: 'token',
      title: '脱敏资产候选草案',
      meta: `${pendingCandidates} 项等待入库审核`,
      actionLabel: '处理',
      onAction: () => navigate(candidatesHref()),
      accentColor: 'var(--color-info)',
    })
  }

  return (
    <VStack gap={3} width="100%" style={{ minWidth: 0 }}>
      <HStack hAlign="between" vAlign="center">
        <HStack gap={2} vAlign="center">
          <Text type="body" weight="semibold">
            待我处理
          </Text>
          <Text type="supporting" hasTabularNumbers>
            {entries.length} 项
          </Text>
        </HStack>
        {allowApproveReview && pendingReviewProjects.length > 0 && (
          <Link href={reviewQueueHref()} isStandalone>
            全部待审
          </Link>
        )}
      </HStack>

      <Card padding={0}>
        {entries.length === 0 ? (
          <HStack padding={4} hAlign="center">
            <Text type="supporting">暂无待办，全部事项已处理完毕。</Text>
          </HStack>
        ) : (
          <VStack gap={0}>
            {entries.map((entry, idx) => (
              <Fragment key={entry.key}>
                {idx > 0 && <Divider />}
                <HStack
                  hAlign="between"
                  vAlign="center"
                  gap={3}
                  padding={3}
                  style={{
                    borderInlineStart: `3px solid ${entry.accentColor}`,
                  }}
                >
                  <VStack gap={1} style={{ minWidth: 0, flex: 1 }}>
                    <HStack gap={2} vAlign="center">
                      {entry.tagVariant === 'warning' ? (
                        <Badge variant="warning" label={entry.tag} />
                      ) : (
                        <Token size="sm" label={entry.tag} />
                      )}
                      <Text
                        type="body"
                        weight="semibold"
                        maxLines={1}
                        wordBreak="break-word"
                      >
                        {entry.title}
                      </Text>
                    </HStack>
                    <Text type="supporting" maxLines={1}>
                      {entry.meta}
                    </Text>
                  </VStack>
                  <Button
                    label={entry.actionLabel}
                    size="sm"
                    variant="secondary"
                    style={{ flexShrink: 0 }}
                    onClick={entry.onAction}
                  />
                </HStack>
              </Fragment>
            ))}
          </VStack>
        )}
      </Card>
    </VStack>
  )
}
