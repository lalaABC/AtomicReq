import { Badge, Grid, Heading, HStack, Text, VStack } from '@astryxdesign/core'
import { ClickableCard } from '@astryxdesign/core/ClickableCard'
import {
  allProjectsHref,
  candidatesHref,
  navigate,
  projectHref,
  reviewQueueHref,
} from '../../shell/router'

type MetricItem = {
  key: string
  label: string
  value: string | number
  onClick: () => void
  tone?: 'warning'
}

export function HomeKpiGrid({
  projectsPending,
  activeCount,
  questionSummary,
  confirmProjectId,
  allowApproveReview,
  pendingReviewTotal,
  allowReviewCandidates,
  candidatesPending,
  pendingCandidates,
}: {
  projectsPending: boolean
  activeCount: number
  questionSummary: {
    isPending: boolean
    isError: boolean
    data?: {
      total_questions?: number
    }
  }
  confirmProjectId?: string
  allowApproveReview: boolean
  pendingReviewTotal: number
  allowReviewCandidates: boolean
  candidatesPending: boolean
  pendingCandidates: number
}) {
  const items: MetricItem[] = [
    {
      key: 'active',
      label: '推进中',
      value: projectsPending ? '…' : activeCount,
      onClick: () => navigate(allProjectsHref()),
    },
    {
      key: 'questions',
      label: '待找客户确认',
      value: questionSummary.isPending
        ? '…'
        : questionSummary.isError
          ? '—'
          : (questionSummary.data?.total_questions ?? 0),
      tone:
        (questionSummary.data?.total_questions ?? 0) > 0
          ? 'warning'
          : undefined,
      onClick: () =>
        navigate(
          confirmProjectId
            ? `${projectHref(confirmProjectId, 'scope')}&focus=question`
            : allProjectsHref(),
        ),
    },
    {
      key: 'reviews',
      label: '待工时评审',
      value: projectsPending ? '…' : pendingReviewTotal,
      tone: pendingReviewTotal > 0 ? 'warning' : undefined,
      onClick: () =>
        navigate(
          allowApproveReview
            ? reviewQueueHref()
            : allProjectsHref(undefined, 'pending_review'),
        ),
    },
  ]

  if (allowReviewCandidates) {
    items.push({
      key: 'candidates',
      label: '入库待审',
      value: candidatesPending ? '…' : pendingCandidates,
      tone: pendingCandidates > 0 ? 'warning' : undefined,
      onClick: () => navigate(candidatesHref()),
    })
  }

  return (
    <Grid columns={items.length} gap={3}>
      {items.map((item) => (
        <ClickableCard
          key={item.key}
          label={item.label}
          padding={3}
          onClick={item.onClick}
        >
          <VStack gap={1}>
            <HStack hAlign="between" vAlign="center" gap={2}>
              <Text type="supporting">{item.label}</Text>
              {item.tone === 'warning' && (
                <Badge variant="warning" label="待处理" />
              )}
            </HStack>
            <Heading level={2}>{item.value}</Heading>
          </VStack>
        </ClickableCard>
      ))}
    </Grid>
  )
}
