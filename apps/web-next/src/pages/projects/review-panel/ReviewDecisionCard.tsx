import {
  Button,
  Card,
  Heading,
  HStack,
  Table,
  type TableColumn,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Link } from '@astryxdesign/core/Link'
import type { ProjectDetail, ProjectRequirement } from '../../../api/client'
import { candidatesHref } from '../../../shell/router'
import { formatHours } from '../projectMeta'
import type { ReviewSummary } from '../reviewAdjustments'
import { type Action, formatDeltaLabel, type Review } from './types'

export function ReviewDecisionCard({
  project,
  current,
  isRejected,
  isApproved,
  approveBanner,
  action,
  canDecide,
  canSubmit,
  allGatesPassed,
  allowSubmit,
  allowPromotions,
  history,
  reviewSummary,
  includedRequirements,
  reviewColumns,
  comment,
  setComment,
}: {
  project: ProjectDetail
  current?: Review
  isRejected: boolean
  isApproved: boolean
  approveBanner: { promotedCount: number } | null
  action: {
    isPending: boolean
    isError: boolean
    error: Error | null
    mutate: (args: { name: Action; review?: Review }) => void
  }
  canDecide: boolean
  canSubmit: boolean
  allGatesPassed: boolean
  allowSubmit: boolean
  allowPromotions: boolean
  history: { isSuccess: boolean }
  reviewSummary: ReviewSummary
  includedRequirements: ProjectRequirement[]
  reviewColumns: TableColumn<ProjectRequirement>[]
  comment: string
  setComment: (value: string) => void
}) {
  return (
    <VStack gap={4}>
      <VStack gap={3}>
        <Heading level={3}>定稿与工时</Heading>

        {isRejected && current && (
          <Banner
            status="warning"
            title={`R${current.version} 评审已退回修订`}
            description={current.comment || '已退回修订，调整后重新锁版送审。'}
          />
        )}

        {isApproved && current && !approveBanner && (
          <Banner
            status="success"
            title={`R${current.version} 工时评审已批准放行`}
            description={`核定总工时 ${formatHours(current.total_hours_after ?? current.total_hours_before)}，已生成审批快照，可导出合同附件。`}
            endContent={
              <Button
                label="下载正式合同附件 (.docx)"
                size="sm"
                variant="primary"
                isDisabled={action.isPending}
                onClick={() =>
                  action.mutate({ name: 'download', review: current })
                }
              />
            }
          />
        )}

        {canDecide && (
          <VStack gap={3}>
            <Card padding={3} variant="muted">
              <HStack gap={2} vAlign="center" wrap="wrap">
                <Text type="body" weight="semibold" hasTabularNumbers>
                  原总工时 {formatHours(reviewSummary.originalTotal)} →
                  核定后总工时 {formatHours(reviewSummary.adjustedTotal)}
                </Text>
                <Text type="supporting" hasTabularNumbers>
                  {reviewSummary.netDelta === 0
                    ? '净变化 0.0h'
                    : `净变化 ${formatDeltaLabel(reviewSummary.netDelta)}`}
                </Text>
                <Text type="supporting">
                  已调整 {reviewSummary.changedCount} 项
                </Text>
              </HStack>
            </Card>

            <VStack gap={0}>
              <Table<ProjectRequirement>
                data={includedRequirements}
                columns={reviewColumns}
                idKey="id"
                density="compact"
                hasHover
                textOverflow="wrap"
              />
            </VStack>
          </VStack>
        )}

        {history.isSuccess && (canSubmit || canDecide) && (
          <TextInput
            label={
              canDecide
                ? '整体评审意见（退回修订时必填，批准通过可选填）'
                : '送审说明（选填）'
            }
            value={comment}
            onChange={setComment}
            placeholder={
              canDecide
                ? '例如：已逐项复核五岗位工时与复用方案，同意按核定工时放行合同'
                : '例如：全部必答客户问题已确认闭环，提请商务组长复核工时'
            }
          />
        )}

        <HStack gap={2} wrap="wrap">
          {project.revision_locked &&
            current?.status === 'approved' &&
            allowSubmit && (
              <Button
                label="开启新修订"
                isDisabled={action.isPending}
                onClick={() => action.mutate({ name: 'revision' })}
              />
            )}
          {canSubmit && history.isSuccess && (
            <Button
              label="锁版并提交评审"
              variant="secondary"
              isDisabled={action.isPending || !allGatesPassed}
              onClick={() => action.mutate({ name: 'submit' })}
            />
          )}
          {canDecide && (
            <>
              <Button
                label={
                  reviewSummary.changedCount > 0
                    ? `批准通过（含 ${reviewSummary.changedCount} 项调时）`
                    : '批准通过'
                }
                variant="primary"
                isDisabled={action.isPending}
                onClick={() => action.mutate({ name: 'approve' })}
              />
              <Button
                label="退回修订"
                isDisabled={!comment.trim() || action.isPending}
                onClick={() => action.mutate({ name: 'reject' })}
              />
            </>
          )}
        </HStack>

        {approveBanner && (
          <Banner
            status="success"
            title="工时评审已批准通过"
            description={
              approveBanner.promotedCount > 0
                ? `已自动抽取 ${approveBanner.promotedCount} 项可复用资产推送至入库待审`
                : '已批准锁版，可下载合同附件。'
            }
            endContent={
              <HStack gap={2} wrap="wrap">
                {current?.status === 'approved' && (
                  <>
                    <Button
                      label="下载正式合同附件 (.docx)"
                      size="sm"
                      variant="secondary"
                      isDisabled={action.isPending}
                      onClick={() =>
                        action.mutate({ name: 'download', review: current })
                      }
                    />
                    <Button
                      label={`下载 R${current.version} 内部 Word`}
                      size="sm"
                      variant="secondary"
                      isDisabled={action.isPending}
                      onClick={() =>
                        action.mutate({
                          name: 'internal-word',
                          review: current,
                        })
                      }
                    />
                  </>
                )}
                {approveBanner.promotedCount > 0 && allowPromotions && (
                  <Link href={candidatesHref()} isStandalone>
                    前往资产入库待审
                  </Link>
                )}
              </HStack>
            }
          />
        )}

        {action.isError && (
          <Banner
            status="error"
            title="操作失败"
            description={action.error?.message ?? ''}
          />
        )}
      </VStack>
    </VStack>
  )
}
