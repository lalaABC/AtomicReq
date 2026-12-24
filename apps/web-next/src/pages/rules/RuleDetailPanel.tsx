import {
  Button,
  Card,
  Divider,
  EmptyState,
  Heading,
  HStack,
  Table,
  Text,
  Token,
  VStack,
} from '@astryxdesign/core'
import type {
  BusinessRuleItem,
  IndustrySolutionSummary,
} from '../../api/client'
import { paramDetailColumns } from './ruleFlowsColumns'
import { ruleTypeLabel, scopeLabel, severityMeta } from './ruleFlowsShared'
import type { ParamDisplayRow } from './ruleParams'
import { StatusLabel } from './StatusLabel'

type Props = {
  activeRule: BusinessRuleItem | null
  activeRuleParamRows: ParamDisplayRow[]
  solutionsByRuleId: Map<string, IndustrySolutionSummary[]>
  openEditRule: (rule: BusinessRuleItem) => void
  openCreateRule: () => void
}

export function RuleDetailPanel({
  activeRule,
  activeRuleParamRows,
  solutionsByRuleId,
  openEditRule,
  openCreateRule,
}: Props) {
  return activeRule ? (
    <VStack gap={4}>
      <HStack hAlign="between" vAlign="start" wrap="wrap" gap={3}>
        <VStack gap={1}>
          <HStack gap={2} vAlign="center" wrap="wrap">
            <Text type="code">{activeRule.code}</Text>
            <Heading level={3}>{activeRule.name}</Heading>
            <StatusLabel status={activeRule.status} />
          </HStack>
          <Text type="supporting">
            {`类型：${ruleTypeLabel(activeRule.rule_type)} · 约束级别：${
              severityMeta(activeRule.severity).label
            } · 适用范围：${scopeLabel(activeRule.scope)} · 版本 v${
              activeRule.version || '1.0.0'
            }`}
          </Text>
        </VStack>

        <Button
          label="编辑规则"
          size="sm"
          variant="secondary"
          onClick={() => openEditRule(activeRule)}
        />
      </HStack>

      <Divider />

      {/* WHEN / THEN 判定逻辑 */}
      <Card variant="muted" padding={3}>
        <VStack gap={4}>
          <Text type="supporting" weight="semibold">
            触发时机与系统判定逻辑（WHEN / THEN）
          </Text>
          <Text type="body">
            {activeRule.statement ||
              activeRule.description ||
              '暂无判定逻辑说明'}
          </Text>
        </VStack>
      </Card>

      {/* 可调参数表 */}
      <VStack gap={2}>
        <HStack hAlign="between" vAlign="center">
          <Text type="body" weight="semibold">
            可调参数表
          </Text>
          <Text type="supporting" hasTabularNumbers>
            共 {activeRuleParamRows.length} 项
          </Text>
        </HStack>
        {activeRuleParamRows.length ? (
          <Table
            data={activeRuleParamRows}
            columns={paramDetailColumns}
            idKey="id"
            density="compact"
          />
        ) : (
          <Text type="supporting">暂无可调参数，可点「编辑规则」补充</Text>
        )}
      </VStack>

      <Divider />

      {/* 关联行业方案 */}
      <VStack gap={4}>
        <Text type="body" weight="semibold">
          关联行业方案
        </Text>
        {(solutionsByRuleId.get(activeRule.id) ?? []).length ? (
          <HStack gap={2} wrap="wrap">
            {(solutionsByRuleId.get(activeRule.id) ?? []).map((sol) => (
              <Token
                key={sol.id}
                size="sm"
                label={`${sol.industry_name} · ${sol.name}`}
              />
            ))}
          </HStack>
        ) : (
          <Text type="supporting">未关联，可在「编辑规则」中绑定</Text>
        )}
      </VStack>
    </VStack>
  ) : (
    <EmptyState
      title="暂无选中的通用业务规则"
      description="一句话描述即可生成规则"
      actions={
        <Button
          label="+ AI 对话新增规则"
          variant="primary"
          onClick={openCreateRule}
        />
      }
    />
  )
}
