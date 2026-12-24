import {
  Button,
  Card,
  HStack,
  Selector,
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
import { RuleParamsEditor } from './RuleParamsEditor'
import { toggleSolutionId } from './ruleFlowsDraft'
import {
  type AssetStatusValue,
  RULE_TYPE_OPTIONS,
  SCOPE_OPTIONS,
  type ScopeValue,
  SEVERITY_OPTIONS,
  type SeverityValue,
  STATUS_OPTIONS,
} from './ruleFlowsShared'
import type { RuleFormController } from './useRuleForm'

export function RuleFormDialog({
  form,
  solutions,
}: {
  form: RuleFormController
  solutions: IndustrySolutionSummary[]
}) {
  const {
    ruleDialogOpen,
    setRuleDialogOpen,
    editingRuleId,
    ruleFormExpanded,
    setRuleFormExpanded,
    ruleAiPrompt,
    setRuleAiPrompt,
    ruleAiHistory,
    ruleCode,
    setRuleCode,
    ruleName,
    setRuleName,
    ruleType,
    setRuleType,
    ruleScope,
    setRuleScope,
    ruleSeverity,
    setRuleSeverity,
    ruleStatus,
    setRuleStatus,
    ruleStatement,
    setRuleStatement,
    ruleParams,
    setRuleParams,
    ruleSolutionIds,
    setRuleSolutionIds,
    saveRuleMutation,
    ruleDraftMutation,
    ruleFormReady,
    handleRuleAiExtract,
  } = form

  return (
    <Dialog
      isOpen={ruleDialogOpen}
      onOpenChange={setRuleDialogOpen}
      purpose="info"
      width="min(48rem, 94vw)"
      maxHeight="min(88dvh, 54rem)"
    >
      <VStack gap={0}>
        <DialogHeader
          title={
            editingRuleId
              ? `编辑通用业务规则（${ruleCode}）`
              : 'AI 对话新增通用业务规则（RL）'
          }
          subtitle={
            editingRuleId ? undefined : '一句话描述自动提取 WHEN/THEN 与参数'
          }
          onOpenChange={setRuleDialogOpen}
        />
        <VStack
          gap={3}
          padding={4}
          isScrollable
          style={{ maxHeight: 'min(66dvh, 38rem)' }}
        >
          {saveRuleMutation.isError && (
            <Banner
              status="error"
              title={editingRuleId ? '更新规则失败' : '创建规则失败'}
              description={
                saveRuleMutation.error instanceof Error
                  ? saveRuleMutation.error.message
                  : '请检查表单输入'
              }
            />
          )}

          {/* AI 一句话生成区 */}
          <Card variant="muted" padding={3}>
            <VStack gap={2}>
              <HStack hAlign="between" vAlign="center">
                <Text type="body" weight="semibold">
                  AI 一句话提取规则
                </Text>
                <Text type="supporting">
                  {ruleFormReady ? '表单已自动填充' : '待输入描述'}
                </Text>
              </HStack>
              <TextArea
                label="业务规则自然语言描述"
                isLabelHidden
                value={ruleAiPrompt}
                onChange={setRuleAiPrompt}
                rows={2}
                placeholder="例如：冷链入库温度超 8℃ 持续 15 分钟即拦截"
              />
              <HStack hAlign="end" gap={2} wrap="wrap">
                <Button
                  label="AI 一句话起草并填表"
                  size="sm"
                  variant="primary"
                  isLoading={ruleDraftMutation.isPending}
                  isDisabled={!ruleAiPrompt.trim()}
                  onClick={() => ruleDraftMutation.mutate(ruleAiPrompt.trim())}
                />
                <Button
                  label="本地快速解析"
                  size="sm"
                  variant="secondary"
                  isDisabled={!ruleAiPrompt.trim()}
                  onClick={handleRuleAiExtract}
                />
              </HStack>
              {ruleDraftMutation.isError && (
                <Banner
                  status="error"
                  title="AI 起草失败"
                  description={
                    ruleDraftMutation.error instanceof Error
                      ? ruleDraftMutation.error.message
                      : '请稍后重试，或改用本地快速解析'
                  }
                />
              )}
              {ruleAiHistory.length > 0 && (
                <VStack gap={4}>
                  {ruleAiHistory.map((turn) => (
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
                已选 {ruleSolutionIds.length} 项
              </Text>
            </HStack>
            {solutions.length ? (
              <HStack gap={2} wrap="wrap">
                {solutions.map((sol) => (
                  <ToggleButton
                    key={sol.id}
                    size="sm"
                    label={`${sol.industry_name} · ${sol.name}`}
                    isPressed={ruleSolutionIds.includes(sol.id)}
                    onPressedChange={(pressed) =>
                      toggleSolutionId(
                        ruleSolutionIds,
                        setRuleSolutionIds,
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
            isOpen={ruleFormExpanded}
            onOpenChange={setRuleFormExpanded}
            trigger={
              <HStack gap={2} vAlign="center">
                <Text type="body" weight="semibold">
                  人工核对 / 手动微调表单
                </Text>
                <Text type="supporting">
                  {ruleFormReady
                    ? `${ruleCode} · ${ruleName}`
                    : '手动填写或核对'}
                </Text>
              </HStack>
            }
          >
            <VStack gap={3} padding={3}>
              <HStack gap={3} wrap="wrap">
                <StackItem size="static" style={{ width: 'min(12rem, 100%)' }}>
                  <TextInput
                    label="规则编码"
                    value={ruleCode}
                    onChange={setRuleCode}
                    isDisabled={Boolean(editingRuleId)}
                    placeholder="RL-001"
                  />
                </StackItem>
                <StackItem size="fill" style={{ minWidth: '14rem' }}>
                  <TextInput
                    label="规则名称"
                    value={ruleName}
                    onChange={setRuleName}
                    placeholder="例如：冷链温控越界告警规则"
                  />
                </StackItem>
              </HStack>
              <HStack gap={3} wrap="wrap">
                <Selector
                  label="规则类型"
                  value={ruleType}
                  onChange={(val) => val && setRuleType(val)}
                  options={RULE_TYPE_OPTIONS}
                  width={168}
                />
                <Selector
                  label="适用范围"
                  value={ruleScope}
                  onChange={(val) => val && setRuleScope(val as ScopeValue)}
                  options={SCOPE_OPTIONS}
                  width={126}
                />
                <Selector
                  label="约束级别"
                  value={ruleSeverity}
                  onChange={(val) =>
                    val && setRuleSeverity(val as SeverityValue)
                  }
                  options={SEVERITY_OPTIONS}
                  width={126}
                />
                <Selector
                  label="状态"
                  value={ruleStatus}
                  onChange={(val) =>
                    val && setRuleStatus(val as AssetStatusValue)
                  }
                  options={STATUS_OPTIONS}
                  width={116}
                />
              </HStack>
              <TextArea
                label="触发时机与系统判定说明（WHEN / THEN）"
                value={ruleStatement}
                onChange={setRuleStatement}
                rows={3}
                placeholder="例如：订单超时未付超过 threshold 分钟即释放库存"
              />
              <RuleParamsEditor
                ruleParams={ruleParams}
                setRuleParams={setRuleParams}
              />
            </VStack>
          </Collapsible>
        </VStack>
        <Divider />
        <HStack hAlign="end" gap={2} padding={4}>
          <Button
            label="取消"
            variant="ghost"
            onClick={() => setRuleDialogOpen(false)}
          />
          <Button
            label={editingRuleId ? '保存修改' : '保存规则'}
            variant="primary"
            isLoading={saveRuleMutation.isPending}
            isDisabled={!ruleFormReady}
            onClick={() => saveRuleMutation.mutate()}
          />
        </HStack>
      </VStack>
    </Dialog>
  )
}
