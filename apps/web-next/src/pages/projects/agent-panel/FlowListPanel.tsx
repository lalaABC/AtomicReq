import {
  Button,
  Card,
  HStack,
  Spinner,
  StatusDot,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Divider } from '@astryxdesign/core/Divider'
import { EmptyState } from '@astryxdesign/core/EmptyState'
import { Token } from '@astryxdesign/core/Token'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useMemo } from 'react'
import {
  type BusinessProcessItem,
  getProcess,
  listProcesses,
  type ProjectFlowItem,
  type ProjectFlowStep,
  type UserInfo,
} from '../../../api/client'
import { canViewAssets } from '../../../auth/permissions'
import { FlowchartCanvas } from '../FlowchartCanvas'
import {
  businessProcessToFlow,
  parseCustomFlowStepsInput,
} from '../flowchartParser'
import { matchesProjectKeywords } from './helpers'

export function FlowListPanel({
  flows,
  flowsPending,
  flowsError,
  savingFlow,
  projectMatchKeywords,
  sending,
  locked,
  onConfirmFlow,
  onDeleteFlow,
  onCreateFlow,
  onFillPrompt,
  onSubmitPrompt,
  readOnly = false,
  flowTitle,
  onFlowTitleChange,
  flowSteps,
  onFlowStepsChange,
  flowExceptions,
  onFlowExceptionsChange,
}: {
  flows: ProjectFlowItem[]
  flowsPending: boolean
  flowsError: string | null
  savingFlow: boolean
  projectMatchKeywords: string[]
  sending: boolean
  locked: boolean
  onConfirmFlow: (flowId: string) => void
  onDeleteFlow: (flowId: string) => void
  onCreateFlow: (payload: {
    title: string
    steps: ProjectFlowStep[]
  }) => Promise<void>
  onFillPrompt: (snippet: string) => void
  onSubmitPrompt: (text: string) => void
  /** 对客演示：只读浏览，隐藏让 AI 补功能/挂载与新建表单。 */
  readOnly?: boolean
  flowTitle: string
  onFlowTitleChange: (value: string) => void
  flowSteps: string
  onFlowStepsChange: (value: string) => void
  flowExceptions: string
  onFlowExceptionsChange: (value: string) => void
}) {
  const previewNewFlowSteps = useMemo(
    () => parseCustomFlowStepsInput(flowSteps, flowExceptions),
    [flowSteps, flowExceptions],
  )

  const queryClient = useQueryClient()
  const sessionUser = queryClient.getQueryData<UserInfo>(['session'])
  const allowAssets = canViewAssets(sessionUser)
  const processesQuery = useQuery({
    queryKey: ['agent-processes'],
    queryFn: () => listProcesses(),
    enabled: allowAssets,
  })

  const sortedLibraryProcesses = useMemo(() => {
    const items = processesQuery.data ?? []
    return items
      .map((item) => {
        const haystack = [item.code, item.name, item.description]
          .filter(Boolean)
          .join(' ')
        const matched = matchesProjectKeywords(haystack, projectMatchKeywords)
        return { item, matched }
      })
      .sort((a, b) => Number(b.matched) - Number(a.matched))
  }, [processesQuery.data, projectMatchKeywords])

  const visibleProcessIds = useMemo(
    () => sortedLibraryProcesses.slice(0, 8).map((entry) => entry.item.id),
    [sortedLibraryProcesses],
  )

  const processDetailsQuery = useQuery({
    queryKey: ['agent-process-details', visibleProcessIds],
    queryFn: async () => {
      const details = await Promise.all(
        visibleProcessIds.map((id) => getProcess(id).catch(() => null)),
      )
      const map: Record<string, BusinessProcessItem> = {}
      for (const detail of details) {
        if (detail) map[detail.id] = detail
      }
      return map
    },
    enabled: visibleProcessIds.length > 0,
  })

  const handleCreateFlow = async (andSubmit: boolean) => {
    const steps = parseCustomFlowStepsInput(flowSteps, flowExceptions)
    if (steps.length < 2 || savingFlow) return
    const title =
      flowTitle.trim() ||
      `${steps[0].label} → … → ${steps[steps.length - 1].label}`
    await onCreateFlow({ title, steps })
    onFlowTitleChange('')
    onFlowStepsChange('')
    onFlowExceptionsChange('')
    if (andSubmit) {
      onSubmitPrompt(
        `请根据项目流程「${title}」（${steps.map((s) => s.label).join(' → ')}）补齐对应功能清单与异常分支。`,
      )
    }
  }

  // 演示态只展示已确认流程，草稿属于内部工作态
  const visibleFlows = readOnly
    ? flows.filter((flow) => flow.status === 'confirmed')
    : flows

  return (
    <VStack gap={4}>
      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <Text type="body" weight="semibold">
            本项目流程
          </Text>
          <Text type="supporting" hasTabularNumbers>
            共 {visibleFlows.length} 条
          </Text>
        </HStack>
        {flowsPending ? (
          <HStack hAlign="center" padding={3}>
            <Spinner label="正在读取项目流程…" />
          </HStack>
        ) : flowsError ? (
          <Banner
            status="error"
            title="项目流程读取失败"
            description={flowsError}
          />
        ) : visibleFlows.length === 0 ? (
          <EmptyState
            title="暂无项目流程"
            description={
              readOnly
                ? '项目确认后的业务流程将在此展示。'
                : 'AI 会在对话里识别流程并落成草稿，也可在下方手工新增。'
            }
          />
        ) : (
          <VStack gap={2}>
            {visibleFlows.map((flow) => (
              <VStack key={flow.id} gap={1}>
                <FlowchartCanvas
                  title={flow.title}
                  steps={flow.steps}
                  badgeLabel={
                    flow.status === 'confirmed'
                      ? '已确认'
                      : flow.source === 'manual'
                        ? '人工新增 · 待确认'
                        : 'AI 草稿 · 待确认'
                  }
                  compact
                />
                <HStack hAlign="end" gap={1} wrap="wrap">
                  {!readOnly && flow.status === 'draft' && (
                    <Button
                      label={savingFlow ? '处理中…' : '确认生效'}
                      size="sm"
                      variant="primary"
                      isDisabled={locked || savingFlow}
                      onClick={() => onConfirmFlow(flow.id)}
                    />
                  )}
                  {!readOnly && (
                    <Button
                      label="让 AI 据此补功能"
                      size="sm"
                      variant="secondary"
                      isDisabled={sending || locked}
                      onClick={() =>
                        onFillPrompt(
                          `请根据项目流程「${flow.title}」（${flow.steps.map((s) => s.label).join(' → ')}）补齐对应功能清单与异常分支。`,
                        )
                      }
                    />
                  )}
                  {!readOnly && (
                    <Button
                      label="移除"
                      size="sm"
                      variant="ghost"
                      isDisabled={locked || savingFlow}
                      onClick={() => onDeleteFlow(flow.id)}
                    />
                  )}
                </HStack>
              </VStack>
            ))}
          </VStack>
        )}
      </VStack>

      <Divider />

      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center" gap={2} wrap="wrap">
          <Text type="body" weight="semibold">
            公司标准流程库参考
          </Text>
          <Text type="supporting" hasTabularNumbers>
            {sortedLibraryProcesses.length} 个标准流程
          </Text>
        </HStack>
        {processesQuery.isPending ? (
          <HStack hAlign="center" padding={3}>
            <Spinner label="正在读取公司标准流程库…" />
          </HStack>
        ) : processesQuery.isError ? (
          <Banner
            status="error"
            title="标准流程库读取失败"
            description={
              processesQuery.error instanceof Error
                ? processesQuery.error.message
                : '请稍后重试'
            }
          />
        ) : sortedLibraryProcesses.length === 0 ? (
          <EmptyState
            title="标准流程库暂无可用流程"
            description="可在下方新增本项目专属流程。"
          />
        ) : (
          <VStack gap={2}>
            {sortedLibraryProcesses.slice(0, 8).map(({ item, matched }) => {
              const detail = processDetailsQuery.data?.[item.id]
              const flowFromProcess = businessProcessToFlow(detail ?? item)
              const chartSteps = flowFromProcess.steps
              const stepSummaryText =
                chartSteps.length > 0
                  ? chartSteps.map((s) => s.label).join(' → ')
                  : item.description || item.name
              return (
                <Card key={item.id} padding={3} variant="muted">
                  <VStack gap={2}>
                    <HStack
                      hAlign="between"
                      vAlign="center"
                      gap={2}
                      wrap="wrap"
                    >
                      <HStack gap={1} vAlign="center" wrap="wrap">
                        <Token size="sm" label={item.code} />
                        <Text type="body" weight="semibold">
                          {item.name}
                        </Text>
                        {matched && (
                          <HStack gap={1} vAlign="center">
                            <StatusDot variant="success" label="推荐匹配" />
                            <Text type="supporting">推荐匹配</Text>
                          </HStack>
                        )}
                      </HStack>
                      {!readOnly && (
                        <Button
                          label="填入对话让 AI 挂载"
                          size="sm"
                          variant="secondary"
                          isDisabled={sending || locked}
                          onClick={() =>
                            onFillPrompt(
                              `请在本项目中挂载公司标准流程 [${item.code}] ${item.name}（链路：${stepSummaryText}），并匹配相应功能与规则。`,
                            )
                          }
                        />
                      )}
                    </HStack>
                    {item.description && (
                      <Text type="supporting">{item.description}</Text>
                    )}
                    {chartSteps.length > 0 ? (
                      <FlowchartCanvas
                        title={flowFromProcess.title}
                        steps={chartSteps}
                        mermaidCode={flowFromProcess.mermaidCode}
                        subtitle={
                          item.sla_policy
                            ? `SLA：${item.sla_policy}`
                            : undefined
                        }
                        compact
                      />
                    ) : processDetailsQuery.isPending ? (
                      <Text type="supporting">
                        正在加载标准流程节点（预计 {item.step_count ?? 0} 步）…
                      </Text>
                    ) : (
                      <Text type="supporting" hasTabularNumbers>
                        共 {item.step_count ?? 0} 个标准流转节点
                      </Text>
                    )}
                  </VStack>
                </Card>
              )
            })}
          </VStack>
        )}
      </VStack>

      {!readOnly && (
        <>
          <Divider />

          <Card padding={3} variant="muted">
            <VStack gap={3}>
              <Text type="body" weight="semibold">
                快捷新增自定义流程
              </Text>
              <TextInput
                label="流程名称"
                size="sm"
                value={flowTitle}
                onChange={onFlowTitleChange}
                placeholder="例如：高额采购多级审批流（选填，默认按首尾步骤命名）"
              />
              <TextInput
                label="流程步骤（用 → 分隔）"
                size="sm"
                value={flowSteps}
                onChange={onFlowStepsChange}
                placeholder="例如：采购申请 → 部门主管审批 → 财务复核 → 总经理会签"
                description="至少 2 步，用 → 或 -> 分隔。"
              />
              <TextInput
                label="异常 / 退回分支（选填）"
                size="sm"
                value={flowExceptions}
                onChange={onFlowExceptionsChange}
                placeholder="例如：财务复核：驳回并退回采购申请修改重提；或 支付失败转异常单人工退费"
                description="如「财务复核：驳回」；留空自动识别分支。"
              />
              {previewNewFlowSteps.length >= 2 && (
                <FlowchartCanvas
                  title={
                    flowTitle.trim() ||
                    `${previewNewFlowSteps[0].label} → … → ${previewNewFlowSteps[previewNewFlowSteps.length - 1].label}`
                  }
                  steps={previewNewFlowSteps}
                  badgeLabel="实时预览"
                  compact
                />
              )}
              <HStack hAlign="end" gap={2} wrap="wrap">
                <Button
                  label="保存至本项目流程"
                  size="sm"
                  variant="secondary"
                  isDisabled={previewNewFlowSteps.length < 2 || savingFlow}
                  onClick={() => void handleCreateFlow(false)}
                />
                <Button
                  label="保存并让 AI 补功能"
                  size="sm"
                  variant="primary"
                  isDisabled={
                    previewNewFlowSteps.length < 2 ||
                    sending ||
                    locked ||
                    savingFlow
                  }
                  onClick={() => void handleCreateFlow(true)}
                />
              </HStack>
            </VStack>
          </Card>
        </>
      )}
    </VStack>
  )
}
