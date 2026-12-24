import {
  Card,
  Divider,
  EmptyState,
  HStack,
  List,
  ListItem,
  Spinner,
  Text,
  TextInput,
  VStack,
} from '@astryxdesign/core'
import { Banner } from '@astryxdesign/core/Banner'
import { MagnifyingGlassIcon } from '@heroicons/react/24/outline'
import type { UseQueryResult } from '@tanstack/react-query'
import type { BusinessProcessItem, BusinessRuleItem } from '../../api/client'
import {
  type ActiveTab,
  rulesStyles,
  ruleTypeLabel,
  scopeLabel,
  severityMeta,
} from './ruleFlowsShared'
import { StatusLabel } from './StatusLabel'

type Props = {
  activeTab: ActiveTab
  keyword: string
  setKeyword: (value: string) => void
  rulesQuery: UseQueryResult<BusinessRuleItem[]>
  processesQuery: UseQueryResult<BusinessProcessItem[]>
  filteredRules: BusinessRuleItem[]
  filteredProcesses: BusinessProcessItem[]
  activeRule: BusinessRuleItem | null
  activeProcess: BusinessProcessItem | null
  setSelectedRuleId: (id: string | null) => void
  setSelectedProcessId: (id: string | null) => void
}

export function RulesFlowsListPanel({
  activeTab,
  keyword,
  setKeyword,
  rulesQuery,
  processesQuery,
  filteredRules,
  filteredProcesses,
  activeRule,
  activeProcess,
  setSelectedRuleId,
  setSelectedProcessId,
}: Props) {
  return (
    <Card padding={0}>
      <VStack gap={0}>
        <VStack gap={2} padding={3}>
          <TextInput
            label="搜索规则或流程"
            isLabelHidden
            value={keyword}
            onChange={setKeyword}
            placeholder={
              activeTab === 'rules'
                ? '搜编码、名称或逻辑…'
                : '搜编码、名称或说明…'
            }
            startIcon={MagnifyingGlassIcon}
            hasClear
            size="sm"
            width="100%"
          />
          <Text type="supporting" hasTabularNumbers>
            {activeTab === 'rules'
              ? `共 ${filteredRules.length} 条通用业务规则`
              : `共 ${filteredProcesses.length} 条通用业务流程`}
          </Text>
        </VStack>
        <Divider />

        {activeTab === 'rules' ? (
          rulesQuery.isPending ? (
            <HStack hAlign="center" padding={6}>
              <Spinner label="正在读取通用业务规则…" />
            </HStack>
          ) : rulesQuery.isError ? (
            <VStack padding={3}>
              <Banner
                status="error"
                title="业务规则读取失败"
                description={
                  rulesQuery.error instanceof Error
                    ? rulesQuery.error.message
                    : '请稍后重试'
                }
              />
            </VStack>
          ) : filteredRules.length ? (
            <VStack gap={0} xstyle={rulesStyles.listScroll}>
              <List density="compact">
                {filteredRules.map((item) => {
                  const isCurrent = activeRule?.id === item.id
                  const sev = severityMeta(item.severity)
                  const paramCount = Object.keys(
                    item.default_params ?? {},
                  ).length
                  return (
                    <ListItem
                      key={item.id}
                      label={item.name}
                      isSelected={isCurrent}
                      xstyle={[isCurrent && rulesStyles.listRowActive]}
                      description={`${item.code} · ${ruleTypeLabel(item.rule_type)} · ${sev.label} · ${paramCount} 项参数`}
                      endContent={<StatusLabel status={item.status} />}
                      onClick={() => setSelectedRuleId(item.id)}
                    />
                  )
                })}
              </List>
            </VStack>
          ) : (
            <VStack padding={3}>
              <EmptyState
                title="暂无匹配规则"
                description="调整搜索词或新建规则"
              />
            </VStack>
          )
        ) : processesQuery.isPending ? (
          <HStack hAlign="center" padding={6}>
            <Spinner label="正在读取通用业务流程…" />
          </HStack>
        ) : processesQuery.isError ? (
          <VStack padding={3}>
            <Banner
              status="error"
              title="业务流程读取失败"
              description={
                processesQuery.error instanceof Error
                  ? processesQuery.error.message
                  : '请稍后重试'
              }
            />
          </VStack>
        ) : filteredProcesses.length ? (
          <VStack gap={0} xstyle={rulesStyles.listScroll}>
            <List density="compact">
              {filteredProcesses.map((item) => {
                const isCurrent = activeProcess?.id === item.id
                const stepCount = item.step_count ?? item.steps?.length ?? 0
                return (
                  <ListItem
                    key={item.id}
                    label={item.name}
                    isSelected={isCurrent}
                    xstyle={[isCurrent && rulesStyles.listRowActive]}
                    description={`${item.code} · ${scopeLabel(item.scope)} · ${stepCount} 个节点`}
                    endContent={<StatusLabel status={item.status} />}
                    onClick={() => setSelectedProcessId(item.id)}
                  />
                )
              })}
            </List>
          </VStack>
        ) : (
          <VStack padding={3}>
            <EmptyState
              title="暂无匹配流程"
              description="调整搜索词或新建流程"
            />
          </VStack>
        )}
      </VStack>
    </Card>
  )
}
