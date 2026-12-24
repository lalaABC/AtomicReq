import {
  Button,
  HStack,
  type TableColumn,
  Text,
  VStack,
} from '@astryxdesign/core'
import { pixel, proportional } from '@astryxdesign/core/Table'
import type { ProjectDetail } from '../../../api/client'
import type { Tone } from '../projectMeta'
import { formatDateTime, formatHours } from '../projectMeta'
import { roundHours } from '../reviewAdjustments'
import { StatusLabel } from './StatusLabel'
import { type Action, formatDeltaLabel, type Review } from './types'

const REVIEW_STATUS_META: Record<string, { label: string; variant: Tone }> = {
  submitted: { label: '待评审', variant: 'warning' },
  pending_approval: { label: '待评审', variant: 'warning' },
  approved: { label: '已批准', variant: 'success' },
  rejected: { label: '已退回', variant: 'error' },
}

export function buildHistoryColumns({
  project,
  isPending,
  mutate,
}: {
  project: ProjectDetail
  isPending: boolean
  mutate: (args: { name: Action; review?: Review }) => void
}): TableColumn<Review>[] {
  return [
    {
      key: 'version',
      header: '版本',
      width: pixel(76),
      renderCell: (review) => (
        <Text type="code" weight="semibold">
          R{review.version}
        </Text>
      ),
    },
    {
      key: 'status',
      header: '状态',
      width: pixel(96),
      renderCell: (review) => {
        const meta = REVIEW_STATUS_META[review.status] ?? {
          label: review.status,
          variant: 'neutral' as Tone,
        }
        return <StatusLabel tone={meta.variant} label={meta.label} />
      },
    },
    {
      key: 'hours',
      header: '核定前后总工时',
      width: pixel(220),
      renderCell: (review) => {
        const hasAfter =
          review.total_hours_after !== null &&
          review.total_hours_after !== undefined
        const delta = hasAfter
          ? roundHours(
              Number(review.total_hours_after) -
                Number(review.total_hours_before),
            )
          : 0
        return (
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="body" hasTabularNumbers>
              {formatHours(review.total_hours_before)} →{' '}
              {hasAfter ? formatHours(review.total_hours_after) : '待核定'}
            </Text>
            {hasAfter && Math.abs(delta) >= 0.05 && (
              <Text type="supporting" hasTabularNumbers>
                {formatDeltaLabel(delta)}
              </Text>
            )}
          </HStack>
        )
      },
    },
    {
      key: 'people',
      header: '提交人 / 审批人',
      width: pixel(150),
      renderCell: (review) => (
        <VStack gap={0}>
          <Text type="body" maxLines={1}>
            提交：{review.submitted_by_name || project.owner_name || '—'}
          </Text>
          {review.reviewed_by_name && (
            <Text type="supporting" maxLines={1}>
              审批：{review.reviewed_by_name}
            </Text>
          )}
        </VStack>
      ),
    },
    {
      key: 'submitted_at',
      header: '提交时间',
      width: pixel(140),
      renderCell: (review) => (
        <Text type="supporting" hasTabularNumbers>
          {formatDateTime(review.submitted_at)}
        </Text>
      ),
    },
    {
      key: 'comment',
      header: '说明 / 意见',
      width: proportional(1.6, { minWidth: 160 }),
      renderCell: (review) => (
        <VStack gap={0}>
          {review.submit_comment && (
            <Text type="supporting" maxLines={2} wordBreak="break-word">
              送审：{review.submit_comment}
            </Text>
          )}
          <Text type="body" maxLines={2} wordBreak="break-word">
            {review.decision_comment ||
              (!review.submit_comment && review.comment) ||
              '—'}
          </Text>
        </VStack>
      ),
    },
    {
      key: 'actions',
      header: '操作',
      width: pixel(320),
      renderCell: (review) =>
        review.status === 'approved' ? (
          <VStack gap={1}>
            <HStack gap={1} wrap="wrap">
              <Button
                label="下载正式合同附件 (.docx)"
                size="sm"
                variant="secondary"
                isDisabled={isPending}
                onClick={() => mutate({ name: 'download', review })}
              />
              <Button
                label={`下载 R${review.version} 内部 Word`}
                size="sm"
                variant="secondary"
                isDisabled={isPending}
                onClick={() => mutate({ name: 'internal-word', review })}
              />
            </HStack>
            {review.confirmation_evidence &&
              review.confirmation_evidence !== 'recorded' && (
                <Text type="supporting">
                  此版本的必答确认状态未知。
                  {review.status === 'approved'
                    ? '可从最近批准版开启修订补核，保留原记录。'
                    : '评审人可退回修订补核。'}
                </Text>
              )}
          </VStack>
        ) : (
          <Text type="supporting">—</Text>
        ),
    },
  ]
}
