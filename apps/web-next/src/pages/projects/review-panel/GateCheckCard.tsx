import {
  Divider,
  Grid,
  Heading,
  HStack,
  Text,
  VStack,
} from '@astryxdesign/core'
import type { ProjectDetail } from '../../../api/client'
import type { useConfirmationState } from '../../../api/confirmation'
import type { ScopeReadiness } from '../../../api/scopeReadiness'
import { formatHours } from '../projectMeta'
import { ScopeReadinessGateBanner } from '../scope-review/ScopeReadinessGateBanner'
import { StatusLabel } from './StatusLabel'

export function GateCheckCard({
  project,
  allGatesPassed,
  hasIncluded,
  confirmation,
  confirmationGateNeedsAction,
  confirmationGateLabel,
  evidenceRecorded,
  openRequiredCount,
  isUnlocked,
  readiness,
  readinessPending,
  readinessError,
  onGoToScope,
}: {
  project: ProjectDetail
  allGatesPassed: boolean
  hasIncluded: boolean
  confirmation: ReturnType<typeof useConfirmationState>
  confirmationGateNeedsAction: boolean
  confirmationGateLabel: string
  evidenceRecorded: boolean
  openRequiredCount: number
  isUnlocked: boolean
  readiness?: ScopeReadiness
  readinessPending?: boolean
  readinessError?: boolean
  onGoToScope?: () => void
}) {
  const closurePassed = Boolean(readiness?.closure_passed)
  const estimatesCompleted = Boolean(readiness?.estimates_completed)
  const pendingEstCount = readiness?.pending_estimate_count ?? 0

  return (
    <VStack gap={4}>
      <VStack gap={3}>
        <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
          <Heading level={3}>锁版送审就绪门禁检查</Heading>
          <StatusLabel
            tone={allGatesPassed ? 'success' : 'warning'}
            label={allGatesPassed ? '全部通过 · 可锁版送审' : '待完成就绪检查'}
          />
        </HStack>
        <Divider />
        <Grid columns={{ minWidth: 200, max: 3 }} gap={4}>
          <VStack gap={1}>
            <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
              <Text type="body" weight="semibold">
                本期已纳入功能
              </Text>
              <StatusLabel
                tone={hasIncluded ? 'success' : 'error'}
                label={
                  hasIncluded
                    ? `通过 · ${project.included_count} 项`
                    : '未通过 · 0 项'
                }
              />
            </HStack>
            <Text type="supporting">
              {hasIncluded
                ? `合计 ${formatHours(project.total_hours)}`
                : '需先在功能清单中至少纳入 1 项需求'}
            </Text>
          </VStack>

          <VStack gap={1}>
            <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
              <Text type="body" weight="semibold">
                客户必答问题
              </Text>
              <StatusLabel
                tone={
                  confirmationGateNeedsAction
                    ? confirmation.isError
                      ? 'error'
                      : 'warning'
                    : confirmation.isPending
                      ? 'neutral'
                      : 'success'
                }
                label={confirmationGateLabel}
              />
            </HStack>
            <Text type="supporting">
              {confirmation.isPending
                ? '正在校验必答确认项…'
                : confirmation.isError
                  ? '读取失败，请刷新重试'
                  : !evidenceRecorded
                    ? '确认状态未知，需先补核再锁版'
                    : openRequiredCount === 0
                      ? '已全部闭环，可锁版'
                      : '先确认必答问题或按常规处理'}
            </Text>
          </VStack>

          <VStack gap={1}>
            <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
              <Text type="body" weight="semibold">
                逻辑闭环审查
              </Text>
              <StatusLabel
                tone={
                  readinessError
                    ? 'error'
                    : readinessPending
                      ? 'neutral'
                      : closurePassed
                        ? 'success'
                        : 'warning'
                }
                label={
                  readinessError
                    ? '读取失败'
                    : readinessPending
                      ? '检查中'
                      : closurePassed
                        ? '已闭环通过'
                        : readiness?.closure_status === 'stale'
                          ? '待复审'
                          : readiness?.closure_verdict
                            ? '存在缺口'
                            : '未发起审查'
                }
              />
            </HStack>
            <Text type="supporting">
              {closurePassed
                ? '方案逻辑与前后端依赖已闭环'
                : '需在功能清单完成逻辑完善并审查通过'}
            </Text>
          </VStack>

          <VStack gap={1}>
            <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
              <Text type="body" weight="semibold">
                共创工时评估
              </Text>
              <StatusLabel
                tone={
                  readinessError
                    ? 'error'
                    : readinessPending
                      ? 'neutral'
                      : estimatesCompleted
                        ? 'success'
                        : 'warning'
                }
                label={
                  readinessError
                    ? '读取失败'
                    : readinessPending
                      ? '检查中'
                      : estimatesCompleted
                        ? '已全部评估'
                        : `待评估 ${pendingEstCount} 项`
                }
              />
            </HStack>
            <Text type="supporting">
              {estimatesCompleted
                ? '全部功能五岗位工时已完备'
                : '请先通过闭环审查并统一评估共创工时'}
            </Text>
          </VStack>

          <VStack gap={1}>
            <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
              <Text type="body" weight="semibold">
                版本编辑态
              </Text>
              <StatusLabel
                tone={isUnlocked ? 'warning' : 'success'}
                label={
                  isUnlocked
                    ? `R${project.revision} 未锁版`
                    : `R${project.revision} 已锁版`
                }
              />
            </HStack>
            <Text type="supporting">
              {isUnlocked
                ? `R${project.revision} 可编辑，可发起定稿锁版`
                : `R${project.revision} 已锁定`}
            </Text>
          </VStack>
        </Grid>
        {isUnlocked && (
          <ScopeReadinessGateBanner
            projectId={project.id}
            readiness={readiness}
            sceneLabel="提交定稿锁版评审"
            onNavigateScope={onGoToScope}
          />
        )}
      </VStack>
    </VStack>
  )
}
