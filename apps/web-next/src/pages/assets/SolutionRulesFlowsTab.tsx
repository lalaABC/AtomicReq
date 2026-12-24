import {
  Divider,
  EmptyState,
  HStack,
  Spinner,
  Text,
  ToggleButton,
  VStack,
} from '@astryxdesign/core'
import type {
  BusinessProcessItem,
  BusinessRuleItem,
  IndustrySolutionDetail,
} from '../../api/client'
import type { useSolutionMutations } from './useSolutionMutations'

export function SolutionRulesFlowsTab(props: {
  detail: IndustrySolutionDetail
  rulesQuery: {
    isPending: boolean
    data: BusinessRuleItem[] | undefined
  }
  processesQuery: {
    isPending: boolean
    data: BusinessProcessItem[] | undefined
  }
  updateRuleFlowMutation: ReturnType<
    typeof useSolutionMutations
  >['updateRuleFlowMutation']
}) {
  const { detail, rulesQuery, processesQuery, updateRuleFlowMutation } = props

  return (
    <VStack gap={4}>
      <HStack hAlign="between" vAlign="center" wrap="wrap" gap={2}>
        <Text type="supporting">勾选即保存，起盘时自动带入项目</Text>
        <Text type="supporting" hasTabularNumbers>
          {`已挂载规则 ${detail.rule_ids?.length ?? 0} · 流程 ${detail.flow_ids?.length ?? 0}`}
        </Text>
      </HStack>

      <VStack gap={2}>
        <Text type="label" weight="semibold">
          业务规则（RL）
        </Text>
        {rulesQuery.isPending ? (
          <Spinner label="正在加载业务规则库…" />
        ) : (rulesQuery.data?.length ?? 0) === 0 ? (
          <EmptyState
            title="暂无可挂载的业务规则"
            description="可先在「规则与流程库」维护"
          />
        ) : (
          <HStack gap={2} wrap="wrap">
            {(rulesQuery.data ?? []).map((rule) => {
              const currentRuleIds = detail.rule_ids ?? []
              const currentFlowIds = detail.flow_ids ?? []
              const selected = currentRuleIds.includes(rule.id)
              return (
                <ToggleButton
                  key={rule.id}
                  label={`${rule.code} · ${rule.name}`}
                  size="sm"
                  isPressed={selected}
                  isDisabled={updateRuleFlowMutation.isPending}
                  onPressedChange={() => {
                    const nextRuleIds = selected
                      ? currentRuleIds.filter((id) => id !== rule.id)
                      : [...currentRuleIds, rule.id]
                    updateRuleFlowMutation.mutate({
                      ruleIds: nextRuleIds,
                      flowIds: currentFlowIds,
                      label: `${selected ? '取消挂载' : '挂载'}规则 ${rule.code}`,
                    })
                  }}
                />
              )
            })}
          </HStack>
        )}
      </VStack>

      <Divider />

      <VStack gap={2}>
        <Text type="label" weight="semibold">
          业务流程（FL）
        </Text>
        {processesQuery.isPending ? (
          <Spinner label="正在加载业务流程库…" />
        ) : (processesQuery.data?.length ?? 0) === 0 ? (
          <EmptyState
            title="暂无可挂载的业务流程"
            description="可先在「规则与流程库」维护"
          />
        ) : (
          <HStack gap={2} wrap="wrap">
            {(processesQuery.data ?? []).map((flow) => {
              const currentRuleIds = detail.rule_ids ?? []
              const currentFlowIds = detail.flow_ids ?? []
              const selected = currentFlowIds.includes(flow.id)
              return (
                <ToggleButton
                  key={flow.id}
                  label={`${flow.code} · ${flow.name}`}
                  size="sm"
                  isPressed={selected}
                  isDisabled={updateRuleFlowMutation.isPending}
                  onPressedChange={() => {
                    const nextFlowIds = selected
                      ? currentFlowIds.filter((id) => id !== flow.id)
                      : [...currentFlowIds, flow.id]
                    updateRuleFlowMutation.mutate({
                      ruleIds: currentRuleIds,
                      flowIds: nextFlowIds,
                      label: `${selected ? '取消挂载' : '挂载'}流程 ${flow.code}`,
                    })
                  }}
                />
              )
            })}
          </HStack>
        )}
      </VStack>
    </VStack>
  )
}
