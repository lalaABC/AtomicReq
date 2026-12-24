import {
  Button,
  Card,
  Divider,
  EmptyState,
  Heading,
  HStack,
  Spinner,
  Table,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import type { UseQueryResult } from '@tanstack/react-query'
import type {
  BusinessProcessItem,
  IndustrySolutionSummary,
} from '../../api/client'
import { stepDetailColumns } from './ruleFlowsColumns'
import { scopeLabel } from './ruleFlowsShared'
import { StatusLabel } from './StatusLabel'

type Props = {
  activeProcess: BusinessProcessItem | null
  activeProcessDetail: BusinessProcessItem | null
  processDetailQuery: UseQueryResult<BusinessProcessItem>
  solutionsByFlowId: Map<string, IndustrySolutionSummary[]>
  openEditFlow: (item: BusinessProcessItem) => void
  openCreateFlow: () => void
}

export function FlowDetailPanel({
  activeProcess,
  activeProcessDetail,
  processDetailQuery,
  solutionsByFlowId,
  openEditFlow,
  openCreateFlow,
}: Props) {
  return activeProcess ? (
    <VStack gap={4}>
      <HStack hAlign="between" vAlign="start" wrap="wrap" gap={3}>
        <VStack gap={1}>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="code">{activeProcess.code}</Text>
            <Heading level={3}>{activeProcess.name}</Heading>
            <StatusLabel status={activeProcess.status} />
          </HStack>
          <Text type="supporting" hasTabularNumbers>
            {`适用范围：${scopeLabel(activeProcess.scope)} · 版本 v${
              activeProcess.version || '1.0.0'
            } · ${
              activeProcessDetail?.steps?.length ??
              activeProcess.step_count ??
              0
            } 个流转节点`}
          </Text>
        </VStack>

        <Button
          label="编辑流程"
          size="sm"
          variant="secondary"
          onClick={() =>
            void openEditFlow(activeProcessDetail ?? activeProcess)
          }
        />
      </HStack>

      <Divider />

      {processDetailQuery.isPending ? (
        <HStack hAlign="center" padding={6}>
          <Spinner label="正在加载流程步骤链…" />
        </HStack>
      ) : processDetailQuery.isError ? (
        <Banner
          status="error"
          title="流程详情加载失败"
          description={
            processDetailQuery.error instanceof Error
              ? processDetailQuery.error.message
              : '请稍后重试'
          }
        />
      ) : (
        <>
          {/* 流程说明与超时升级 SLA */}
          <Card variant="muted" padding={3}>
            <VStack gap={2}>
              <VStack gap={4}>
                <Text type="supporting" weight="semibold">
                  超时升级 / SLA 策略
                </Text>
                <Text type="body">
                  {activeProcessDetail?.sla_policy || '未配置，可在编辑中补充'}
                </Text>
              </VStack>
              {activeProcessDetail?.description && (
                <VStack gap={4}>
                  <Text type="supporting" weight="semibold">
                    流程说明
                  </Text>
                  <Text type="supporting">
                    {activeProcessDetail.description}
                  </Text>
                </VStack>
              )}
            </VStack>
          </Card>

          {/* 多角色流转节点步骤链 */}
          <VStack gap={2}>
            <HStack hAlign="between" vAlign="center">
              <Text type="body" weight="semibold">
                多角色流转节点步骤链
              </Text>
              <Text type="supporting" hasTabularNumbers>
                共 {activeProcessDetail?.steps?.length ?? 0} 步
              </Text>
            </HStack>
            {activeProcessDetail?.steps?.length ? (
              <Table
                data={activeProcessDetail.steps}
                columns={stepDetailColumns}
                idKey="step_key"
                density="compact"
              />
            ) : (
              <Text type="supporting">暂无步骤，可点「编辑流程」添加</Text>
            )}
          </VStack>

          <Divider />

          {/* 关联行业方案 */}
          <VStack gap={4}>
            <Text type="body" weight="semibold">
              关联行业方案
            </Text>
            {(solutionsByFlowId.get(activeProcess.id) ?? []).length ? (
              <HStack gap={2} wrap="wrap">
                {(solutionsByFlowId.get(activeProcess.id) ?? []).map((sol) => (
                  <Token
                    key={sol.id}
                    size="sm"
                    label={`${sol.industry_name} · ${sol.name}`}
                  />
                ))}
              </HStack>
            ) : (
              <Text type="supporting">未关联，可在「编辑流程」中绑定</Text>
            )}
          </VStack>
        </>
      )}
    </VStack>
  ) : (
    <EmptyState
      title="暂无选中的通用业务流程"
      description="一句话描述即可生成流程与 SLA"
      actions={
        <Button
          label="+ AI 对话新增流程"
          variant="primary"
          onClick={openCreateFlow}
        />
      }
    />
  )
}
