import {
  Button,
  Card,
  HStack,
  Selector,
  Spinner,
  StackItem,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { Collapsible } from '@astryxdesign/core/Collapsible'
import { Dialog, DialogHeader } from '@astryxdesign/core/Dialog'
import { Divider } from '@astryxdesign/core/Divider'
import { TextArea } from '@astryxdesign/core/TextArea'
import { ToggleButton } from '@astryxdesign/core/ToggleButton'
import type { IndustrySolutionSummary } from '../../api/client'
import { FlowStepsEditor } from './FlowStepsEditor'
import { toggleSolutionId } from './ruleFlowsDraft'
import {
  type AssetStatusValue,
  SCOPE_OPTIONS,
  type ScopeValue,
  STATUS_OPTIONS,
} from './ruleFlowsShared'
import type { FlowFormController } from './useFlowForm'

export function FlowFormDialog({
  form,
  solutions,
}: {
  form: FlowFormController
  solutions: IndustrySolutionSummary[]
}) {
  const {
    flowDialogOpen,
    setFlowDialogOpen,
    editingProcessId,
    loadingEditProcess,
    flowFormExpanded,
    setFlowFormExpanded,
    flowAiPrompt,
    setFlowAiPrompt,
    flowAiHistory,
    flowCode,
    setFlowCode,
    flowName,
    setFlowName,
    flowScope,
    setFlowScope,
    flowStatus,
    setFlowStatus,
    flowDesc,
    setFlowDesc,
    flowSla,
    setFlowSla,
    flowSteps,
    setFlowSteps,
    flowSolutionIds,
    setFlowSolutionIds,
    saveProcessMutation,
    flowDraftMutation,
    flowFormReady,
    handleFlowAiExtract,
  } = form

  return (
    <Dialog
      isOpen={flowDialogOpen}
      onOpenChange={setFlowDialogOpen}
      purpose="info"
      width="min(54rem, 94vw)"
      maxHeight="min(88dvh, 54rem)"
    >
      <VStack gap={0}>
        <DialogHeader
          title={
            editingProcessId
              ? `编辑通用业务流程（${flowCode}）`
              : 'AI 对话新增通用业务流程（FL）'
          }
          subtitle={
            editingProcessId ? undefined : '一句话描述自动生成节点链与 SLA'
          }
          onOpenChange={setFlowDialogOpen}
        />
        <VStack
          gap={3}
          padding={4}
          isScrollable
          style={{ maxHeight: 'min(66dvh, 38rem)' }}
        >
          {saveProcessMutation.isError && (
            <Banner
              status="error"
              title={editingProcessId ? '更新流程失败' : '创建流程失败'}
              description={
                saveProcessMutation.error instanceof Error
                  ? saveProcessMutation.error.message
                  : '请检查表单输入'
              }
            />
          )}

          {loadingEditProcess ? (
            <HStack hAlign="center" padding={6}>
              <Spinner label="正在加载流程步骤链…" />
            </HStack>
          ) : (
            <>
              {/* AI 一句话生成区 */}
              <Card variant="muted" padding={3}>
                <VStack gap={2}>
                  <HStack hAlign="between" vAlign="center">
                    <Text type="body" weight="semibold">
                      AI 一句话提取流程与 SLA
                    </Text>
                    <Text type="supporting">
                      {flowFormReady
                        ? `已生成 ${flowSteps.length} 步`
                        : '待输入描述'}
                    </Text>
                  </HStack>
                  <TextArea
                    label="业务流程自然语言描述"
                    isLabelHidden
                    value={flowAiPrompt}
                    onChange={setFlowAiPrompt}
                    rows={2}
                    placeholder="例如：大额退款需主管初审、总监终审，超时自动升级"
                  />
                  <HStack hAlign="end" gap={2} wrap="wrap">
                    <Button
                      label="AI 一句话起草并填表"
                      size="sm"
                      variant="primary"
                      isLoading={flowDraftMutation.isPending}
                      isDisabled={!flowAiPrompt.trim()}
                      onClick={() =>
                        flowDraftMutation.mutate(flowAiPrompt.trim())
                      }
                    />
                    <Button
                      label="本地快速解析"
                      size="sm"
                      variant="secondary"
                      isDisabled={!flowAiPrompt.trim()}
                      onClick={handleFlowAiExtract}
                    />
                  </HStack>
                  {flowDraftMutation.isError && (
                    <Banner
                      status="error"
                      title="AI 起草失败"
                      description={
                        flowDraftMutation.error instanceof Error
                          ? flowDraftMutation.error.message
                          : '请稍后重试，或改用本地快速解析'
                      }
                    />
                  )}
                  {flowAiHistory.length > 0 && (
                    <VStack gap={4}>
                      {flowAiHistory.map((turn) => (
                        <Banner
                          key={turn.id}
                          status="info"
                          title={`输入：${turn.prompt}`}
                          description={turn.summary}
                        />
                      ))}
                    </VStack>
                  )}
                </VStack>
              </Card>

              {/* 关联行业方案复选胶囊 */}
              <VStack gap={2}>
                <HStack hAlign="between" vAlign="center">
                  <Text type="supporting" weight="semibold">
                    关联行业方案
                  </Text>
                  <Text type="supporting" hasTabularNumbers>
                    已选 {flowSolutionIds.length} 项
                  </Text>
                </HStack>
                {solutions.length ? (
                  <HStack gap={2} wrap="wrap">
                    {solutions.map((sol) => (
                      <ToggleButton
                        key={sol.id}
                        size="sm"
                        label={`${sol.industry_name} · ${sol.name}`}
                        isPressed={flowSolutionIds.includes(sol.id)}
                        onPressedChange={(pressed) =>
                          toggleSolutionId(
                            flowSolutionIds,
                            setFlowSolutionIds,
                            sol.id,
                            pressed,
                          )
                        }
                      />
                    ))}
                  </HStack>
                ) : (
                  <Text type="supporting">暂无可选行业方案。</Text>
                )}
              </VStack>

              <Divider />

              <Collapsible
                isOpen={flowFormExpanded}
                onOpenChange={setFlowFormExpanded}
                trigger={
                  <HStack gap={2} vAlign="center">
                    <Text type="body" weight="semibold">
                      人工核对 / 手动微调表单
                    </Text>
                    <Text type="supporting">
                      {flowFormReady
                        ? `${flowCode} · ${flowName}`
                        : '手动填写或核对'}
                    </Text>
                  </HStack>
                }
              >
                <VStack gap={3} padding={3}>
                  <HStack gap={3} wrap="wrap">
                    <StackItem
                      size="static"
                      style={{ width: 'min(11rem, 100%)' }}
                    >
                      <TextInput
                        label="流程编码"
                        value={flowCode}
                        onChange={setFlowCode}
                        isDisabled={Boolean(editingProcessId)}
                        placeholder="FL-001"
                      />
                    </StackItem>
                    <StackItem size="fill" style={{ minWidth: '14rem' }}>
                      <TextInput
                        label="流程名称"
                        value={flowName}
                        onChange={setFlowName}
                        placeholder="例如：大额退款多级协同流程"
                      />
                    </StackItem>
                    <Selector
                      label="适用范围"
                      value={flowScope}
                      onChange={(val) => val && setFlowScope(val as ScopeValue)}
                      options={SCOPE_OPTIONS}
                      width={122}
                    />
                    <Selector
                      label="状态"
                      value={flowStatus}
                      onChange={(val) =>
                        val && setFlowStatus(val as AssetStatusValue)
                      }
                      options={STATUS_OPTIONS}
                      width={116}
                    />
                  </HStack>
                  <TextInput
                    label="超时升级 / SLA 策略（可选）"
                    value={flowSla}
                    onChange={setFlowSla}
                    placeholder="例如：48 小时未审批自动升级至总监"
                  />
                  <TextArea
                    label="流程说明"
                    value={flowDesc}
                    onChange={setFlowDesc}
                    rows={2}
                    placeholder="流程适用场景与协同边界"
                  />
                  <FlowStepsEditor
                    flowSteps={flowSteps}
                    setFlowSteps={setFlowSteps}
                  />
                </VStack>
              </Collapsible>
            </>
          )}
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="ghost"
            onClick={() => setFlowDialogOpen(false)}
          />
          <Button
            label={editingProcessId ? '保存修改' : '保存流程'}
            variant="primary"
            isLoading={saveProcessMutation.isPending}
            isDisabled={!flowFormReady || loadingEditProcess}
            onClick={() => saveProcessMutation.mutate()}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
